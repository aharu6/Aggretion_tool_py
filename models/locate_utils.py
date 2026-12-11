"""locate（病棟）列の値を解釈する共通関数（#75）。

【背景】
locate 列の形式はデータの作られ方によってばらつく:
- 文字列化されたリスト: "['A', 'B']"
- 素の文字列: "A"
- すでにリスト型の値: ['A', 'B']

以前は各所で ast.literal_eval を直接使っていたため、文字列化リスト
以外の形式が来ると例外（素の文字列では SyntaxError、リスト型では
ValueError）になり、アップロード直後の処理でアプリ全体が落ちた。
一方 dtgroupby の has_location だけは3形式に対応しており、
コードベース内で locate 形式への前提が食い違っていた。
今後は locate の解釈はこのモジュールの関数に統一する。

【使い方】
- parse_locate(value): 病棟名のリストを返す（空・解釈不能は []）
- first_location(value, default): 先頭の病棟名を返す。
  複数病棟が記載された行を先頭の病棟に寄せる集計で使う
"""
import ast
import re

import pandas as pd


def parse_locate(value):
    """locate の値を病棟名のリストに解釈して返す。

    対応する形式:
    - リスト／タプル／セット: そのままリスト化して返す
    - 文字列化リスト（"['A', 'B']"）: ast.literal_eval で解釈する
    - 素の文字列（"A"）: ["A"] として扱う
    - NaN / None / 空文字 / 空リスト: [] を返す

    解釈できない文字列は例外にせず、素の文字列として扱う
    （形式のばらつきでアプリ全体を落とさないための方針）。
    """
    if isinstance(value, (list, tuple, set)):
        return list(value)
    if value is None:
        return []
    if not isinstance(value, str):
        # 数値などのスカラー。NaN は空として扱い、それ以外は文字列化する
        try:
            if pd.isna(value):
                return []
        except (TypeError, ValueError):
            pass
        return [str(value)]
    text = value.strip()
    if text == "":
        return []
    if text.startswith("["):
        try:
            parsed = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            return [text]
        if isinstance(parsed, (list, tuple, set)):
            return list(parsed)
        return [str(parsed)]
    # 区切り文字で病棟名が並列された素の文字列（例: "DI,3F" "DI・3F"）は
    # 分割して返す。分割しないと "DI" と一致せず、DI の問い合わせ業務が
    # 問い合わせ応需に変換されない（#53）。
    parts = [p.strip() for p in re.split(r"[,、・/／]", text)]
    parts = [p for p in parts if p]
    return parts if parts else [text]


def first_location(value, default="Unknown"):
    """locate の先頭の病棟名を返す。空の場合は default を返す。

    複数病棟が記載された行を「先頭の病棟」に寄せて集計する
    各グラフ共通のルール。空欄行の扱いは呼び出し側の方針に合わせ、
    デフォルトでは 'Unknown'（行を消さずに表示する用途向け）。
    """
    locations = parse_locate(value)
    return locations[0] if locations else default
