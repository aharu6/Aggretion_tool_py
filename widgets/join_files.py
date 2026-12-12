import dask.dataframe as dd
import pandas as pd
from io import StringIO
import chardet
import re
import hashlib
import streamlit as st
from concurrent.futures import ThreadPoolExecutor,as_completed
from resizeDataframe.creaningDataframe import cleaning_df
class JoinFiles:
    def __init__(self, files):
        self.files = files


    def join(self):
        def safe_decode(file_bytes):
            """複数のエンコーディングを試してファイルをデコード"""
            # cp932 は Windows の「ANSI」保存（メモ帳等）の実体で、
            # shift_jis の上位互換。①～髙﨑など cp932 固有文字を含む
            # ファイルは shift_jis ではデコードに失敗するため候補に入れる（#62）。
            # utf-16 は誤判定でも例外にならず文字化けのまま通ってしまうので最後に置く。
            encodings = ['utf-8', 'cp932', 'shift_jis', 'euc_jp', 'utf-16']
            detected = chardet.detect(file_bytes)
            if detected['encoding']:
                encodings.insert(0, detected['encoding'])

            # chardet が encoding=None を返した経路でも、候補を順に試す
            # （以前は if の中でのみ試行していたため、その経路では
            # 引数不足の UnicodeDecodeError で TypeError になっていた。#81）
            for encoding in encodings:
                try:
                    return file_bytes.decode(encoding)
                except (UnicodeDecodeError, LookupError):
                    continue
            raise UnicodeDecodeError(
                "unknown", file_bytes, 0, 1,
                "すべてのエンコーディングでデコードに失敗しました。",
            )
        
        
        combined_df = None

        def process_single_file(file):
            """1ファイルを読み込む。

            戻り値: 成功時は (DataFrame, None)、読み込めずスキップする
            場合は (None, (ファイル名, 理由)) を返す。スキップを
            print だけで済ませると Streamlit の画面に何も出ず、
            そのファイルのデータが集計から漏れたことに利用者が
            気付けないため、理由を呼び出し側で集めて警告表示する（#74）
            """
            date_part = re.search(r'(\d{4}-\d{1,2}-\d{1,2})', file.name)
            if date_part is None:
                return None, (file.name, "ファイル名から日付（YYYY-M-D形式）を取得できませんでした")
            try:
                if hasattr(file,"read"):
                    content = StringIO(safe_decode(file.getvalue()))
                    df = pd.read_csv(content) 
                else:
                    df = pd.read_csv(file)
                    

                # 日付はファイル内の date 列を優先する（本人の決定
                # 2026-12-07、#81）。以前はファイル名の日付で一律に
                # 上書きしていたため、複数日分を含むファイルだと
                # 期間フィルタがすべてファイル名の日付で判定されていた。
                # date 列が無い・解釈できない行だけ、ファイル名の日付で補う。
                filename_date = pd.to_datetime(date_part.group(0), format="%Y-%m-%d")
                if "date" in df.columns:
                    df["date"] = pd.to_datetime(df["date"], errors="coerce")
                    df["date"] = df["date"].fillna(filename_date)
                else:
                    df["date"] = filename_date
                return df, None
            except Exception as e:
                print(f"ファイルの処理中にエラーが発生しました: {file.name}, エラー: {e}")
                return None, (file.name, f"読み込みに失敗しました: {e}")
        
        # 以前は作業フォルダ配下のサブフォルダも走査して CSV を読んでいたが、
        # その結果はアップロード分の結合で常に上書き（または破棄）され
        # 使われなかったうえ、文字列パスを process_single_file に渡すため
        # サブフォルダに CSV があると AttributeError で結合全体が落ちた。
        # アップロード方式に一本化し、走査処理は削除した（#73）
        # 同じファイル（ファイル名と中身が一致）を誤って2回アップロード
        # すると二重計上されてしまうため、2件目以降は警告して除外する
        # （#81。本人の決定 2026-12-07）
        unique_files = []
        duplicate_files = []
        seen_keys = set()
        for file in self.files:
            if hasattr(file, "getvalue"):
                key = (file.name, hashlib.sha256(file.getvalue()).hexdigest())
            else:
                key = (str(file), None)
            if key in seen_keys:
                duplicate_files.append(file.name if hasattr(file, "name") else str(file))
            else:
                seen_keys.add(key)
                unique_files.append(file)
        if duplicate_files:
            st.warning(
                "次のファイルは同じファイルが重複していたため、集計から除外しました:\n"
                + "\n".join(f"- {name}" for name in duplicate_files)
            )

        dataframes=[]
        skipped_files=[]
        with ThreadPoolExecutor(max_workers=4) as executor:
            future_to_file = {executor.submit(process_single_file,file):file for file in unique_files}

            # 完了順（as_completed）で結合すると、行の並びが実行ごとに
            # 変わってしまう（#80）。結果はアップロードされたファイルの
            # 順序で並べ直してから結合し、順序を決定的にする。
            results = {}
            for future in as_completed(future_to_file):
                results[future_to_file[future]] = future.result()

            for file in unique_files:
                df, skipped_info = results[file]
                if df is not None:
                    dataframes.append(df)
                if skipped_info is not None:
                    skipped_files.append(skipped_info)

        if skipped_files:
            details = "\n".join(
                f"- {name}: {reason}" for name, reason in skipped_files
            )
            st.warning(
                "次のファイルは読み込めなかったため、集計から除外しました:\n"
                + details
            )

                
        if dataframes:
            total_rows = sum(len(df) for df in dataframes)

            if total_rows < 100000:
                combined_df = pd.concat(dataframes,ignore_index=True)
            else:
                dask_dfs = [dd.from_pandas(df,npartitions=1) for df in dataframes]
                combined_df = dd.concat(dask_dfs,ignore_index=True).compute()

            # 結合後は日付順に安定ソートし、同じデータからは常に
            # 同じ行順の結果が得られるようにする（#80）。
            # 同一日付内はファイル順・元の行順を保つ（kind="stable"）。
            if "date" in combined_df.columns:
                combined_df = combined_df.sort_values(
                    "date", kind="stable"
                ).reset_index(drop=True)

            # 場所の概念がない業務（委員会・勉強会参加・WG活動・1on1・
            # 業務調整・休憩）は locate を消してから返す。
            # import だけされて長く呼ばれていなかった前処理を、
            # 結合結果に対して実際に効くよう配線した（#77）
            combined_df = cleaning_df(combined_df)

            return combined_df
        
        else:
            return None
