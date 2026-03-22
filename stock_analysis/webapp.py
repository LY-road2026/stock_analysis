# webapp.py (v4 - 本地最终版)
# 一个功能强大的交互式股票分析工具，为在本地电脑运行而优化。
# Author: 大企鹅

import streamlit as st
import pandas as pd
import numpy as np
import matplotlib
import matplotlib.pyplot as plt
import requests
import json
import platform
import os
from io import StringIO
from datetime import datetime, timedelta

# --- Matplotlib 后端和字体设置 ---
matplotlib.use("Agg")

# --- 智能中文字体设置 ---
try:
    if platform.system() == 'Windows':
        plt.rcParams['font.sans-serif'] = ['SimHei']
    elif platform.system() == 'Darwin':
        plt.rcParams['font.sans-serif'] = ['Heiti TC']
    else:
        plt.rcParams['font.sans-serif'] = ['WenQuanYi Micro Hei']
    plt.rcParams['axes.unicode_minus'] = False
except Exception as e:
    st.warning(f"中文字体设置可能失败，图表中的中文可能无法正常显示。错误: {e}")

# --- 核心功能函数 ---

def get_secid(stock_code):
    """根据股票代码判断并生成东方财富API所需的secid。"""
    if stock_code.startswith('60') or stock_code.startswith('68'):
        return f"1.{stock_code}"
    if stock_code.startswith('00') or stock_code.startswith('30') or stock_code.startswith('15'):
        return f"0.{stock_code}"
    return f"0.{stock_code}"


@st.cache_data(ttl=3600)
def fetch_stock_data(stock_code, days_to_fetch):
    """从东方财富API获取指定股票的日K线数据。"""
    secid = get_secid(stock_code)
    # 动态计算起始日期，往回推 1.5 倍天数确保覆盖节假日
    end_date = datetime.today()
    start_date = end_date - timedelta(days=int(days_to_fetch * 1.5))
    beg_str = start_date.strftime('%Y%m%d')
    end_str = end_date.strftime('%Y%m%d')
    url = (
        f"https://push2his.eastmoney.com/api/qt/stock/kline/get"
        f"?fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58"
        f"&ut=7eea3edcaed734bea9cbfc24409ed989&klt=101&fqt=1"
        f"&secid={secid}&beg={beg_str}&end={end_str}&lmt={days_to_fetch}"
    )
    headers = {'User-Agent': 'Mozilla/5.0'}

    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        json_str = response.text
        # 如果是JSONP格式（以jsonp_开头），才去掉前后缀
        if json_str.startswith('jsonp_'):
            json_str = json_str[json_str.find('{'):-1]
        data = json.loads(json_str)

        if not data.get('data') or not data['data'].get('klines'):
            return None

        klines = data['data']['klines']
        csv_lines = ["Date,Open,High,Low,Close,Volume"]
        for line in klines:
            fields = line.split(',')
            csv_line = f"{fields[0]},{fields[1]},{fields[3]},{fields[4]},{fields[2]},{fields[5]}"
            csv_lines.append(csv_line)

        df = pd.read_csv(StringIO("\n".join(csv_lines)), index_col='Date', parse_dates=True)
        return df

    except Exception as e:
        st.error(f"获取数据时出错: {e}")
        return None


def moving_average_strategy(data, short_ma, long_ma):
    """执行均线交叉策略"""
    signals = pd.DataFrame(index=data.index)
    signals['short_mavg'] = data['Close'].rolling(window=short_ma, min_periods=1, center=False).mean()
    signals['long_mavg'] = data['Close'].rolling(window=long_ma, min_periods=1, center=False).mean()
    signals['signal'] = 0.0
    signals.loc[signals.index[short_ma:], 'signal'] = np.where(
        signals['short_mavg'][short_ma:] > signals['long_mavg'][short_ma:], 1.0, 0.0
    )
    signals['positions'] = signals['signal'].diff()
    return signals


# --- Streamlit 网页界面布局 ---

st.set_page_config(layout="wide")
st.title('📈 均线交叉策略分析工具 (本地最终版)')

# --- 侧边栏参数设置 ---
st.sidebar.header('⚙️ 参数设置')
stock_code_input = st.sidebar.text_input('股票或ETF代码', '000988')
days_to_analyze = st.sidebar.slider('分析最近N个交易日', min_value=20, max_value=500, value=252, step=1)
short_ma_input = st.sidebar.number_input('短期均线 (天)', min_value=1, max_value=50, value=5, step=1)
long_ma_input = st.sidebar.number_input('长期均线 (天)', min_value=10, max_value=200, value=20, step=1)

# --- 主界面 ---
if st.sidebar.button('🚀 开始分析'):
    if not stock_code_input:
        st.warning('请输入有效的股票代码。')
    elif short_ma_input >= long_ma_input:
        st.warning('短期均线必须小于长期均线。')
    else:
        with st.spinner(f'正在获取 {stock_code_input} 最近 {days_to_analyze} 天的数据...'):
            stock_data = fetch_stock_data(stock_code_input, days_to_analyze)

        if stock_data is not None and not stock_data.empty:
            st.success(f'成功获取 {stock_code_input} 最近 {len(stock_data)} 个交易日的数据！')

            signals = moving_average_strategy(stock_data, short_ma_input, long_ma_input)

            st.subheader(f'策略分析图表 (短期: {short_ma_input}天, 长期: {long_ma_input}天)')
            fig, ax1 = plt.subplots(figsize=(14, 8))

            stock_data['Close'].plot(ax=ax1, color='black', lw=1.5, label='收盘价')
            signals[['short_mavg', 'long_mavg']].plot(
                ax=ax1, lw=2.0, label=[f'短期均线({short_ma_input})', f'长期均线({long_ma_input})']
            )
            ax1.plot(
                signals.loc[signals.positions == 1.0].index,
                signals.short_mavg[signals.positions == 1.0],
                '^', markersize=10, color='g', label='买入信号'
            )
            ax1.plot(
                signals.loc[signals.positions == -1.0].index,
                signals.short_mavg[signals.positions == -1.0],
                'v', markersize=10, color='r', label='卖出信号'
            )

            ax1.set_ylabel('价格')
            ax1.set_title(f'{stock_code_input} 均线策略分析')
            ax1.legend()
            ax1.grid(True)
            st.pyplot(fig)

            st.subheader('最近10日策略数据')
            st.dataframe(signals.tail(10))

        else:
            st.error(f'无法获取 {stock_code_input} 的数据，请检查代码是否正确。')

st.sidebar.info('本工具由大企鹅在主人的指导下构建。')
