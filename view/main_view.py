import streamlit as st
from widgets.join_files import JoinFiles
from dtgroupby.groupbytaskcount import GroupByTaskCount
from resizeDataframe.tidy_data import tidy_data
from resizeDataframe.drawChart import (
    count_task,
    task_heatmap,
    time_count_avg,
    comment_data,
    report_destination_data,
    total_time_per_task,
    self_task_ratio,
    collect_all_charts_data,
    collect_about_chart,
    simple_task_time_chart,
    count_task_chart,
)
from resizeDataframe.location_charts import (
    collect_location_charts_data,
    componentChart_location,
    time_per_locate_chart,
    task_per_location,
)
from resizeDataframe.download_utils import (create_download_package,create_df_download_package)
from models.task_list import Task_list
from models.locate_utils import first_location

#ユニークな病棟名の抽出
def extract_unique_locations(dataframe):
    if 'locate' not in dataframe.columns:
        return []
    df = dataframe.copy()
    df = df[df['locate'].notnull()]
    df['locate'] = df['locate'].apply(lambda x: first_location(x, default=''))
    df = df[['locate']].drop_duplicates().reset_index(drop=True)
    return df['locate'].tolist()

import hashlib
import pandas as pd
def get_dataframe_hash(df):
    return hashlib.md5(pd.util.hash_pandas_object(df,index=True).values).hexdigest()
from config.release_notes import get_release_notes


def downlad_handler(collected_data_handler,filtered_data,combined_data,task_list=None):
    # 一括ダウンロードボタン
        st.markdown("---")
        st.subheader("データ一括ダウンロード")
        if st.button("グラフとデータフレームを収集", key="collect_data_button"):
            with st.spinner("データを収集中..."):
                charts_and_data = collected_data_handler(filtered_data, combined_data, task_list=task_list)
                if charts_and_data:
                    zip_buffer = create_download_package(charts_and_data)
                    st.download_button(
                        label="📥 ZIPファイルをダウンロード",
                        data=zip_buffer,
                        file_name="業務分析レポート.zip",
                        mime="application/zip"
                    )
                    st.success(f"✅ {len(charts_and_data)}件のデータを収集しました")
                else:
                    st.warning("ダウンロード可能なデータが見つかりませんでした")
def View():
    st.title("日誌集計ツール")
    st.markdown("このアプリケーションは複数のCSVファイルを結合し、集計を行うツールです。")
    st.markdown("最初にcsvファイルを含むフォルダをアップロードしてください")
    with st.expander("リリースノート",expanded=False):
        st.markdown(get_release_notes())
    combined_data=None
    #フォルダを読み込む
    uploadfiles =st.sidebar.file_uploader(
        "フォルダを選択してください",accept_multiple_files='directory')
    #TODO:フォルダは複数選択できるようにする
    
    if uploadfiles:
        combined_data = JoinFiles(uploadfiles).join()

    # 前回slider値を追跡
    if 'prev_slider' not in st.session_state:
        st.session_state.prev_slider = None
    
    #TODO ファイル読み込み中のプログレスバーを表示、中に読み込んだデータを元に集計項目を作成する旨を記載
    slider = st.sidebar.pills("表示モード",options=["概要","病棟別分析","業務別分析","データ加工"])

    if st.session_state.prev_slider != slider:
        #前の選択をクリア
        if 'locate_select' in st.session_state:
            del st.session_state['locate_select']
        if 'name_select' in st.session_state:
            del st.session_state['name_select']
        st.session_state.prev_slider = slider
        st.rerun()



    if combined_data is not None:
        #ハッシュ値で変更を検知、変更ある場合のみ。select_locate_listを更新
        current_hash = get_dataframe_hash(combined_data)
        if st.session_state.get('combined_data_hash') != current_hash:
            st.session_state.select_locate_list = extract_unique_locations(combined_data)
            st.session_state.combined_data_hash = current_hash
            #データが変わったら、新しいデータに存在しない病棟・個人名の選択をクリアする
            if 'locate_select' in st.session_state:
                del st.session_state['locate_select']
            if 'name_select' in st.session_state:
                del st.session_state['name_select']

        select_locate_list = st.session_state.select_locate_list

        if slider == "概要":
            #日付以外に病棟名や個人名で絞り込みを行う
            locate_select =st.sidebar.multiselect(label="病棟の絞り込み",options=select_locate_list,key='locate_select')
            name_select = st.sidebar.multiselect(label="個人名の選択",options=combined_data["phName"].unique(),key='name_select')


            st.sidebar.markdown("期間選択")
            date_range = st.sidebar.date_input("日付範囲を選択してください",[])
            #task_記録された回数
            #名前や期間で絞り込みあれば反映する
            #旧ツールの業務名で新ツールのデータを統一する
            #件数を統一した動作に変更する
            taskname_tydir=st.toggle(label="旧ツールの業務名で統一",key="taskname_tpggle",value=False)
            filtered_data=GroupByTaskCount(combined_data).group_by_task_count(
                date_range=date_range,locate_select=locate_select,name_select=name_select,taskname_tydir=taskname_tydir)
            #NAを含む行の除去
            filtered_data = filtered_data.dropna(subset=['task'])
            st.subheader("各タスクの合計時間")
            total_time_per_task(filtered_data,combined_data)
            st.markdown("業務内容ごとの件数と1件あたりの時間")
            count_task(filtered_data,combined_data)
            st.subheader("時間帯ごとに業務が記録された回数")
            task_heatmap(filtered_data,combined_data)
            st.subheader("その他コメント")
            comment_data(filtered_data,combined_data)
            st.subheader("薬剤管理情報提供書の宛先別集計")
            report_destination_data(filtered_data,combined_data)

            st.subheader("個人ごとの集計")
            st.markdown("業務割合")
            self_task_ratio(filtered_data,combined_data)
            st.markdown("時間・件数・1件あたりの時間")
            time_count_avg(filtered_data,combined_data)
            # 一括ダウンロードボタン
            downlad_handler(collect_about_chart,filtered_data,combined_data)
        elif slider == "病棟別分析":
            #日付以外に病棟名や個人名で絞り込みを行う
            locate_select =st.sidebar.multiselect(label="病棟の絞り込み",options=select_locate_list)
            name_select = st.sidebar.multiselect(label="個人名の選択",options=combined_data["phName"].unique())

            st.sidebar.markdown("期間選択")
            date_range = st.sidebar.date_input("日付範囲を選択してください",[])
            #task_記録された回数
            #名前や期間で絞り込みあれば反映する
            taskname_tydir=st.toggle(label="旧ツールの業務名で統一",key="taskname_tpggle",value=False)
            filtered_data=GroupByTaskCount(combined_data).group_by_task_count(
                date_range=date_range,locate_select=locate_select,name_select=name_select,taskname_tydir=taskname_tydir )
            #NAを含む行の除去
            filtered_data = filtered_data.dropna(subset=['task'])
            st.subheader("病棟ごとの集計")
            componentChart_location(filtered_data,combined_data)
            st.markdown("時間の合計")#locateごとに作成する
            time_per_locate_chart(filtered_data,combined_data)
            st.markdown("記録された業務内容と総時間")
            task_per_location(filtered_data,combined_data)     
            
            downlad_handler(collect_location_charts_data,filtered_data,combined_data)

        elif slider == "業務別分析":
            st.sidebar.markdown("期間選択")
            date_range = st.sidebar.date_input("日付範囲を選択してください",[])
            taskname_tydir=st.toggle(label="旧ツールの業務名で統一",key="taskname_tpggle",value=False)
            filtered_data= GroupByTaskCount(combined_data).group_by_task_count(
                date_range=date_range,locate_select=None,name_select=None,taskname_tydir=taskname_tydir )
            #NAを含む行の除去
            filtered_data = filtered_data.dropna(subset=['task'])
            
            #絞り込みは日付のみ
            st.sidebar.markdown("結合結果のプレビュー")
            if filtered_data is not None:
                st.sidebar.dataframe(filtered_data.head(10))
            else:
                st.sidebar.dataframe(combined_data.head(10))    
            
            #読み込んだデータに基づいて、taskを抽出、存在するtaskごとにチャートを作成
            task_list = filtered_data['task'].unique() if filtered_data is not None else combined_data['task'].unique()
            task_definitions = Task_list(filtered_data, combined_data).list()
            for task in task_list:
                st.divider()
                st.markdown(f"{task}")
                definition = task_definitions.get(task, {})
                chart_type = definition.get("chart_func", "count_task_chart")
                if chart_type == "simple_task_time_chart":
                    simple_task_time_chart(filtered_data, combined_data,
                                        task_name=task, 
                                        to_hours=definition.get('to_hours', False), 
                                        chart_key=definition.get('chart_key', None)
                                        )
                elif chart_type == "count_task_chart":
                    count_task_chart(filtered_data,combined_data,
                                    task_name=task,
                                    show_dataframe=definition.get("show_dataframe", False),
                                    chart_key=definition.get("chart_key", None),
                                    chart=definition.get("chart", True),
                                    to_hours=definition.get("to_hours", False),
                                    show_total=definition.get("show_total", False)
                                    )
                
            
            # 一括ダウンロードボタン
            downlad_handler(collect_all_charts_data,filtered_data,combined_data,task_list=task_list)
        elif slider == "データ加工":
            st.markdown("統合データの保存・加工")
            st.text("結合されたデータフレームを加工してダウンロードできます")
            
            st.divider()
            st.markdown("オうプションを選択してください")
            st.divider()
            
            st.sidebar.markdown("期間選択")
            date_range = st.sidebar.date_input("日付範囲を選択してください",[])
            taskname_tydir=st.toggle(label="旧ツールの業務名で統一",key="taskname_tpggle",value=False)
            filtered_data= GroupByTaskCount(combined_data).group_by_task_count(
                date_range=date_range,locate_select=None,name_select=None,taskname_tydir=taskname_tydir )
            
            #NAを含む行の除去
            check_na_drop = st.toggle(label="欠損値を含む行を削除",key="na_drop_toggle",value=False)
            if check_na_drop:
                filtered_data = filtered_data.dropna()
            change_name = 0
            st.write("名前を番号へ変換し、匿名化を行います")
            st.toggle(label="名前の匿名化",key="rename_toggle",value=False)
            if st.session_state.rename_toggle:
                change_name = 1
            st.markdown("加工データの作成とダウンロード")
            if st.button("加工データを作成",key="create_tidy_data"):
                with st.spinner("データを加工中..."):
                    tidy_df,name_mapping_df = tidy_data(filtered_data,combined_data,change_name)
                    st.dataframe(tidy_df.head())
                    if tidy_df is not None and not tidy_df.empty:
                        zip_buffer = create_df_download_package(tidy_df,name_mapping_df)
                        st.download_button(
                            label="📥 加工データをダウンロード",
                            data=zip_buffer,
                            file_name="加工データ.zip",
                            mime="application/zip"
                        )
                        st.success("✅ データを作成しました")
                    else:
                        st.warning("データの作成に失敗しました")