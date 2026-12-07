import streamlit as st
from view.TASK_COLOR_MAP import TASK_COLOR_MAP
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
from models.task_list import Task_list
from models.locate_utils import first_location

def _get_data(filtered_data,combined_data):
    return filtered_data if filtered_data is not None else combined_data
    
def _calculate_time(count,to_hours = False):
    time_min = count * 15
    return time_min / 60 if to_hours else time_min


class ChartDataExtractor:
    def __init__(self,filtered_data,combined_data):
        self.df=_get_data(filtered_data,combined_data)
        
    def extract_task_data(self,task_name,to_hours = False):
        """特定の業務に絞った、薬剤師ごとの時間を算出する関数"""
        df = self.df[['phName','task']].copy()
        df = df[df['task'] ==task_name]
        df = df.groupby('phName').size().reset_index(name='count')
        time_label = 'time_hr' if to_hours else 'time_min'
            
        df[time_label] = _calculate_time(df['count'],to_hours)
        fig = go.Figure(
            data=[
                go.Bar(
                    name="総時間(hr)" if to_hours else "総時間(min)",
                    x=df['phName'],y=df[time_label],
                    marker_color=TASK_COLOR_MAP.get(task_name))
            ]
        )
        fig.update_layout(
            xaxis_title="薬剤師名",
            yaxis_title="総時間(hr)" if to_hours else "総時間(min)",
        )
        total_df = df.agg({'count': 'sum', time_label: 'sum'}).to_frame().T
        """df['phName':薬剤師名,'count','time_hr' or 'time_min']"""
        return fig,df,total_df
    
    def _create_count_chart_data(self,task_name=False,colors=False,
                                to_hours=False):
        """件数付き集計のチャートデータを作成"""
        df = self.df[['phName','task','count']].copy()
        if task_name:
            df = df[df['task'] ==task_name]
        df = df.groupby(['phName','task']).agg(
            count_sum = ('count','sum'),
            size_count = ('task','size')
        ).reset_index()
        df['time'] = df['size_count']*15
        if to_hours:
            df['time_hr'] = df['time'] / 60
        else:
            df['time_min'] = df['time']
            
        df['time_per_count'] = df['time'] / df['count_sum']
        
        fig = go.Figure(
            data=[
                go.Bar(name="件数(件)",x=df['phName'],y=df['count_sum'],marker_color=colors[0] if colors else None),
                go.Bar(name="1件あたりの時間(hr)" if to_hours else "1件あたりの時間(min)",x=df['phName'],y=df['time_per_count'],marker_color=colors[1] if colors else None)
            ]
        )
        fig.update_layout(
            xaxis_title="薬剤師名",
            yaxis_title="件数(件)/1件あたりの時間(hr)" if to_hours else "件数(件)/1件あたりの時間(min)",
        )
        total_df = df.agg({'count_sum': 'sum', 'time': 'sum'}).to_frame().T
        """df['phName':薬剤師名,'count_sum','time','time_per_count']"""
        return fig,df,total_df
    

"""--各タスクの合計時間--"""
def create_total_time_per_task(filtered_data,combined_data):
    def _extract_data(df):
        df = df[['task','count']]
        df=df.groupby('task').size().reset_index(name='times')
        df['times'] = df['times']*15
        df['times'] =df['times']/60
        return df
    
    df =_extract_data(filtered_data if filtered_data is not None else combined_data)
    fig = px.bar(data_frame=df,x='task',y='times',labels={'task':'業務名','times':'総時間(hr)'})
    return fig,df

def total_time_per_task(filtered_data,combined_data):
    fig,df = create_total_time_per_task(filtered_data,combined_data)
    st.plotly_chart(fig,key="total_time_per_task_chart")
    
"""---業務内容ごとの件数と1件あたりの時間---"""
def count_task(filtered_data,combined_data):
    fig,df,total_df = ChartDataExtractor(filtered_data=filtered_data,combined_data=combined_data)._create_count_chart_data(
        task_name=False,colors=False
    )
    st.plotly_chart(fig,key="count_task_chart") 
    
"""--時間帯ごとに業務が記録された回数--"""
def create_task_heatmap(filtered_data,combined_data):
    def _extract_data(df):
        df = df[['phName','time','task']]
        df = df.groupby(['task','time']).size().reset_index(name = "count")
        df['sort_time'] = df["time"].astype(str).fillna("")
        df["sort_time"]=df["sort_time"].str.strip().str.split(" ").str[0]
        df["sort_time"]=pd.to_datetime(df["sort_time"],format="%H:%M",errors="coerce")
        # sort_values は新しい DataFrame を返すため、代入しないと
        # ソート結果が捨てられてしまう（#78）。時刻順に並べ替えることで、
        # ヒートマップの時間軸の並びが入力順に依存しなくなる。
        df = df.sort_values("sort_time", kind="stable")
        return df
    
    df = _extract_data(filtered_data if filtered_data is not None else combined_data)
    
    fig = px.density_heatmap(
        data_frame=df,
        x="time",
        y="task",
        z="count",
        labels={'time':'時間','task':'業務内容','count':'記録回数'}
    )
    fig.update_layout(
        xaxis_title="時間",
        yaxis_title="業務内容",
    )
    return fig,df

def task_heatmap(filtered_data,combined_data):
    fig,df = create_task_heatmap(filtered_data,combined_data)
    st.plotly_chart(fig,key="task_heatmap_chart")

"""--その他コメント--"""
def create_comment_data(filtered_data,combined_data):
    """
    コメント一覧用のデータを作成する。

    locate の解釈は共通関数 first_location（models/locate_utils）に
    統一している（#75）。空欄（NaN/None/空文字）は 'Unknown' に
    置き換え（#70）、素の文字列やリスト型の値でも例外にならない。
    コメント行そのものは表示対象なので、他の集計関数のように
    行ごと除外はしない。
    """
    df = _get_data(filtered_data, combined_data)
    df = df[['phName','comment','time','locate','date']]
    df = df[df['comment'].notnull() & (df['comment'] !='')]
    df['locate'] = df['locate'].apply(first_location)
    return df

def comment_data(filtered_data,combined_data):
    df = create_comment_data(filtered_data,combined_data)
    st.dataframe(df,column_config={'phName':'薬剤師名','comment':'コメント','time':'時間','locate':'病棟','date':'日付'})

"""--薬剤管理情報提供書の宛先別集計（#95）--"""
# daily-report #426 で、薬剤管理情報提供書の作成時に選んだ宛先が
# comment 列へ追記される。その文言を手がかりに宛先を判定する。
# 3つ目の宛先（c）は未確定のため、どちらの文言も含まない行は
# 「未分類」として数える（取りこぼしを可視化する）。c が判明したら
# この対応表に1行足すだけでよい。
REPORT_TASK_KEYWORD = "薬剤管理情報提供書"
REPORT_DESTINATIONS = [
    ("保険薬局への情報提供", "保険薬局"),
    ("病院等他の医療機関への情報提供", "病院等他の医療機関"),
]

def classify_report_destination(comment):
    """
    comment の文言から薬剤管理情報提供書の宛先を判定する。

    daily-report 側では選択した宛先の文言が comment へ追記される
    想定（#426）。comment が空・欠損の場合は「未分類」を返す。
    """
    if not isinstance(comment, str):
        return "未分類"
    for phrase, label in REPORT_DESTINATIONS:
        if phrase in comment:
            return label
    return "未分類"

def create_report_destination_data(filtered_data, combined_data):
    """
    薬剤管理情報提供書の作成行を宛先別に集計する（#95）。

    対象は task に「薬剤管理情報提供書」を含む行。宛先ごとに
    件数（count 列の合計）と時間（time 列の合計）を出す。
    対象行が無ければ空の DataFrame を返す。
    """
    df = _get_data(filtered_data, combined_data)
    df = df[df["task"].astype(str).str.contains(REPORT_TASK_KEYWORD, na=False)].copy()
    if df.empty:
        return df
    df["宛先"] = df["comment"].apply(classify_report_destination)
    summary = (
        df.groupby("宛先", as_index=False)
        .agg(件数=("count", "sum"), 時間=("time", "sum"))
        .sort_values("宛先")
        .reset_index(drop=True)
    )
    return summary

def report_destination_data(filtered_data, combined_data):
    df = create_report_destination_data(filtered_data, combined_data)
    if df.empty:
        st.markdown("薬剤管理情報提供書の記録はありません")
    else:
        st.dataframe(df)

"""--個人ごとの集計 ・業務割合--"""
def create_self_task_ratio(filtered_data,combined_data):
    def _extract_data(df):
        df = df[['phName','task']]
        df = df.groupby(['phName','task']).size().reset_index(name='count')
        total_counts = df.groupby('phName')['count'].sum().reset_index(name='total_count')
        merged_df = pd.merge(df, total_counts, on='phName')
        merged_df['task_ratio'] = merged_df['count'] / merged_df['total_count']
        return merged_df

    df = _extract_data(filtered_data if filtered_data is not None else combined_data)

    fig = px.bar(
        df,
        x='task_ratio',
        y='phName',
        color='task',
        orientation='h',
        color_discrete_map=TASK_COLOR_MAP,
        labels={'phName':'薬剤師名','task_ratio':'業務割合','task':'業務内容'},
            )
    fig.update_layout(
        barmode='stack',
    )
    return fig,df

def self_task_ratio(filtered_data,combined_data):
    """個人毎の業務割合チャート"""
    fig,df = create_self_task_ratio(filtered_data,combined_data)
    st.plotly_chart(fig,key='self_task_ratio_chart')
    
"""--個人ごとの集計 ・時間・件数・1件あたりの時間--"""
def create_time_count_avg(filtered_data,combined_data):
    fig,df,total_df  = ChartDataExtractor(filtered_data=filtered_data,combined_data=combined_data)._create_count_chart_data(
        task_name=False,colors=False
    )
    #record_countは不要なので削除
    df = df[['phName','task','count_sum','time','time_per_count']]
    
    #平均値dfを追加
    avg_df = df.groupby('task').agg(
        avg_total_count = ('count_sum','mean'),
        avg_total_time = ('time','mean'),
        avg_time_per_count = ('time_per_count','mean')
    ).reset_index()
    avg_df = avg_df[['task','avg_total_count','avg_total_time','avg_time_per_count']]
    avg_df = avg_df.rename(columns={
        'avg_total_count':'count_sum',
        'avg_total_time':'time',
        'avg_time_per_count':'time_per_count'
    })
    #phName列は不要なので削除
    avg_df = avg_df[['task','count_sum','time','time_per_count']]
    
    return df,avg_df

def time_count_avg(filtered_data,combined_data):
    df,avg_df = create_time_count_avg(filtered_data,combined_data)
    if (df['time_per_count'] == float('inf')).any():
        st.info("1件あたりの時間が算出できないデータがあります。件数が0の可能性があります。")
    st.dataframe(df,column_config={'phName':'薬剤師名','task':'業務内容','count_sum':'総件数','time':'総時間(min)','time_per_count':'1件あたりの時間(min)'})    

    st.markdown("業務別平均値")
    if (avg_df['time_per_count'] == float('inf')).any():
        st.info("1件あたりの時間が算出できないデータがあります。件数が0の可能性があります。")
    st.dataframe(avg_df,column_config={'task':'業務内容','count_sum':'総件数','time':'総時間(min)','time_per_count':'1件あたりの時間(min)'})


"""--汎用グラフ関数--"""
def simple_task_time_chart(filtered_data, combined_data, task_name, to_hours=False, chart_key=None):
    """extract_task_data + px.bar の共通処理をまとめた汎用関数"""
    fig,df,total_df = ChartDataExtractor(filtered_data, combined_data).extract_task_data(
        task_name=task_name, to_hours=to_hours
    )
    time_col = 'time_hr' if to_hours else 'time_min'
    time_label = '総時間(hr)' if to_hours else '総時間(min)'
    
    key = chart_key if chart_key else f"simple_task_time_chart_{task_name}"
    st.plotly_chart(fig, key=key)


def count_task_chart(filtered_data, combined_data, task_name=None,chart_key=None, show_dataframe=False, show_total=False, chart=False,to_hours=False,):
    """_create_count_chart_data + 表示処理をまとめた汎用関数
    - task_name: 対象の業務名
    - chart_key: Streamlitのチャートに渡すキー（省略時は自動生成）
    - show_dataframe: データフレームを表示するか
    - show_total: 全薬剤師の合計行を表示するか
    - chart: チャートを表示するか
    - to_hours: 時間を時間単位で表示するか（デフォルトは分単位）
    
    """    
    time_col = 'time_hr' if to_hours else 'time_min'
    time_label = '総時間(hr)' if to_hours else '総時間(min)'
    
    fig, df, total_df = ChartDataExtractor(filtered_data, combined_data)._create_count_chart_data(
        task_name=task_name, colors=False,to_hours=to_hours
    )
    key = chart_key if chart_key else f"count_task_chart_{task_name}"
    if chart:
        st.plotly_chart(fig, key=key)
    if df.empty:
        st.info("該当データが存在しません。")
        return
    if (df['time_per_count'] == float('inf')).any():
        st.info("1件あたりの時間が算出できないデータがあります。件数が0の可能性があります。")
    if show_dataframe:
        st.dataframe(
            df[['phName', 'count_sum', time_col, 'time_per_count']],
            column_config={
                'phName': '薬剤師名',
                'count_sum': '総件数',
                time_col: time_label,
                'time_per_count': '1件あたりの時間(min)',
            },
        )
            
    if show_total:
        total_df = df.agg({'count_sum': 'sum', time_col: 'sum'}).to_frame().T
        st.markdown("全薬剤師合計")
        st.dataframe(total_df, column_config={'count_sum': '総件数', time_col: time_label})
    
    


def collect_about_chart(filtered_data, combined_data):
    results = []
    PLOTLY_COLORS = ['#2B66C2',"#93C7FA"]
    """_summary_

            st.subheader("各タスクの合計時間")
            total_time_per_task(filtered_data,combined_data)
            st.markdown("業務内容ごとの件数と1件あたりの時間")
            count_task(filtered_data,combined_data)
            st.subheader("時間帯ごとに業務が記録された回数")
            task_heatmap(filtered_data,combined_data)
            st.subheader("その他コメント")
            comment_data(filtered_data,combined_data)
            st.subheader("個人ごとの集計")
            st.markdown("業務割合")
            self_task_ratio(filtered_data,combined_data)
            st.markdown("時間・件数・1件あたりの時間")
            time_count_avg(filtered_data,combined_data)
    """
    def get_total_time_per_task():
        fig,df = create_total_time_per_task(filtered_data,combined_data)
        return fig,df
    
    def get_count_task():
        fig,df,total_df = ChartDataExtractor(filtered_data=filtered_data,combined_data=combined_data)._create_count_chart_data(
        task_name=False,colors=False
    )
        return fig,df
    
    def get_task_heatmap():
        fig,df = create_task_heatmap(filtered_data,combined_data)
        return fig,df
    
    def get_comment_data():
        df = create_comment_data(filtered_data,combined_data)
        return None,df  # グラフは不要なのでNoneを返す
    
    def get_report_destination_data():
        df = create_report_destination_data(filtered_data,combined_data)
        return None,df  # グラフは不要なのでNoneを返す
    
    def get_self_task_ratio():
        fig,df = create_self_task_ratio(filtered_data,combined_data)
        return fig,df
    
    def get_time_self_count():
        df,avg_df = create_time_count_avg(filtered_data,combined_data)
        return None,df  # グラフは不要なのでNoneを返す
    
    def get_time_count_avg():
        df,avg_df = create_time_count_avg(filtered_data,combined_data)
        return None,avg_df  # グラフは不要なのでNoneを返す
    
    data_functions = [
        ('各タスクの合計時間', get_total_time_per_task),
        ('業務内容ごとの件数と1件あたりの時間', get_count_task),
        ('時間帯ごとに業務が記録された回数', get_task_heatmap),
        ('その他コメント', get_comment_data),
        ('薬剤管理情報提供書の宛先別集計', get_report_destination_data),
        ('個人ごとの集計・業務割合', get_self_task_ratio),
        ('個人ごとの集計・時間・件数・1件あたりの時間', get_time_self_count),
        ('平均時間・件数・1件あたりの時間', get_time_count_avg),
    ]
    for name,func in data_functions:
        try:
            fig,df = func()
            results.append({'name': name, 'fig': fig, 'df': df})
        except Exception as e:
            st.warning(f"{name}のデータ収集中にエラーが発生しました: {e}")
            
    return results


def collect_all_charts_data(filtered_data, combined_data,task_list=None):
    """
    全てのグラフとデータフレームを収集する関数
    
    Returns:
        list: [{'name': str, 'fig': plotly.Figure, 'df': pd.DataFrame}, ...]
    """
    results = []
    
    PLOTLY_COLORS = [
        '#2B66C2',"#93C7FA"
    ]
    task_list = task_list if task_list is not None else combined_data['task'].unique()
    definitions = Task_list(filtered_data, combined_data).list()
    data_functions = []
    # 各関数からデータを抽出（表示はせずにデータのみ取得）
    for task in task_list:
        definition = definitions.get(task, {})
        # lambda の中で definition をそのまま参照すると、Python の
        # 遅延束縛により実行時点の値（＝ループ最後の業務の定義）を
        # 見てしまう。task と同様にデフォルト引数で束縛し、この周の
        # 定義を固定する（to_hours の取り違え防止）
        if definition.get('chart_func') == 'simple_task_time_chart':
            data_functions.append(
                (definition.get('task_name', f"chart_{task}"), 
                lambda t=task, d=definition: ChartDataExtractor(filtered_data, combined_data).extract_task_data(
                    task_name=t, to_hours=d.get('to_hours', False)
                ))
            )
        elif definition.get('chart_func') == 'count_task_chart':
            data_functions.append(
                (definition.get('task_name', f"chart_{task}"), 
                lambda t=task, d=definition: ChartDataExtractor(filtered_data, combined_data)._create_count_chart_data(
                    task_name=t, colors=PLOTLY_COLORS, to_hours=d.get('to_hours', False)
                )))
        else:
            print(f"Warning: タスク '{task}' はTask_listに定義がないため、収集をスキップしました")
    print("追加したタスクの関数:",data_functions)    

    for name, func in data_functions:
        try:
            fig, df, total_df = func()
            if df is not None and not df.empty:
                    results.append({'name': name, 'fig': fig, 'df': df,'total_df':total_df})
                
        except Exception as e:
            print(f"Error collecting data for {name}: {e}")
    
    return results