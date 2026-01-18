import streamlit as st
import pandas as pd
import glob
import os

# 设置网页标题和布局
st.set_page_config(page_title="2020版车险商业险计算器(完整版)", layout="wide")


# --- 核心计算逻辑类 ---
class ChinaAutoInsurance2020:
    def __init__(self, data_dir):
        self.data = {}
        self.tpl_limits = ['10万', '15万', '20万', '30万', '50万', '100万',
                           '150万', '200万', '300万', '400万', '500万', '600万', '800万', '1000万']
        self.load_data(data_dir)

    def load_data(self, data_dir):
        # 排除非地区性的说明文件
        special_files = ['费率使用说明', '绝对免赔额系数表', '附加险', '车损险示例']
        all_csv_files = glob.glob(os.path.join(data_dir, '*.csv'))

        for f in all_csv_files:
            filename = os.path.basename(f)
            if ' - ' in filename:
                region_part = filename.split(' - ')[-1].replace('.csv', '')
            else:
                region_part = filename.replace('.csv', '')

            if any(s in region_part for s in special_files) or len(region_part) > 10:
                continue

            try:
                self.parse_regional_file(region_part, f)
            except Exception:
                pass

    def parse_regional_file(self, region, filepath):
        with open(filepath, 'r', encoding='utf-8-sig') as f:
            lines = [l.strip() for l in f.readlines()]

        idx_tpl_start = -1
        idx_holiday = -1
        idx_scratch = -1

        for i, line in enumerate(lines):
            if '车辆使用性质' in line and '第三者责任保险' in line and idx_tpl_start == -1: idx_tpl_start = i
            if '法定节假日限额翻倍保险' in line: idx_holiday = i
            if '车身划痕损失险' in line: idx_scratch = i

        if idx_tpl_start == -1: return
        if region not in self.data: self.data[region] = {'tpl': [], 'holiday': [], 'scratch': []}

        # 1. 解析三责 & 座位
        data_start = idx_tpl_start + 2
        data_end = idx_holiday if idx_holiday != -1 else len(lines)

        current_usage = ""
        for i in range(data_start, data_end):
            parts = lines[i].split(',')
            if len(parts) < 10: continue
            if parts[0].strip(): current_usage = parts[0].strip()
            v_type = parts[2].strip()
            if not v_type or "备注" in v_type: continue

            tpl_premiums = {}
            for j, limit in enumerate(self.tpl_limits):
                try:
                    tpl_premiums[limit] = float(parts[3 + j])
                except:
                    tpl_premiums[limit] = 0.0

            try:
                nums = [float(p) for p in parts[-5:] if p.replace('.', '', 1).isdigit()]
                if len(nums) >= 2:
                    driver, passenger = nums[-2], nums[-1]
                else:
                    driver, passenger = 0.0, 0.0
            except:
                driver, passenger = 0.0, 0.0

            self.data[region]['tpl'].append({
                'usage': current_usage.replace('\n', ''),
                'type': v_type,
                'tpl': tpl_premiums,
                'driver': driver,
                'passenger': passenger
            })

        # 2. 解析节假日
        if idx_holiday != -1:
            hol_start = idx_holiday + 3
            hol_end = idx_scratch if idx_scratch != -1 else len(lines)
            current_usage = ""
            for i in range(hol_start, hol_end):
                parts = lines[i].split(',')
                if len(parts) < 5: continue
                if parts[0].strip(): current_usage = parts[0].strip()
                v_type = parts[2].strip()
                if not v_type or "备注" in v_type: continue
                premiums = {}
                for j, limit in enumerate(self.tpl_limits):
                    try:
                        premiums[limit] = float(parts[4 + j])
                    except:
                        pass
                self.data[region]['holiday'].append(
                    {'usage': current_usage.replace('\n', ''), 'type': v_type, 'premiums': premiums})

        # 3. 解析划痕
        if idx_scratch != -1:
            scr_start = idx_scratch + 5
            current_usage = ""
            for i in range(scr_start, len(lines)):
                parts = lines[i].split(',')
                if len(parts) < 5: continue
                if parts[0].strip(): current_usage = parts[0].strip()
                try:
                    amount = float(parts[2])
                except:
                    continue
                rates = {}
                try:
                    rates['<2yr_<30k'] = float(parts[3])
                    rates['<2yr_30-50k'] = float(parts[4])
                    rates['<2yr_>50k'] = float(parts[5])
                    rates['>=2yr_<30k'] = float(parts[6])
                    rates['>=2yr_30-50k'] = float(parts[7])
                    rates['>=2yr_>50k'] = float(parts[8])
                except:
                    pass
                self.data[region]['scratch'].append(
                    {'usage': current_usage.replace('\n', ''), 'amount': amount, 'rates': rates})

    # --- 关键修改点：确保这里有 che_sun_pure 参数 ---
    def calculate(self, region, usage, v_type, tpl_limit, driver_limit, passenger_limit, seat_count,
                  scratch_limit, car_age_years, car_price, holiday_doubling,
                  che_sun_pure,  # 必须包含这个参数
                  ncd, traffic, auto_pricing):

        if region not in self.data: return None, "未找到该地区数据"
        reg_data = self.data[region]

        tpl_entry = next((e for e in reg_data['tpl'] if usage in e['usage'] and v_type in e['type']), None)
        if not tpl_entry: return None, f"未找到 {usage}-{v_type} 的费率"

        details = {}
        total_pure = 0.0

        # 1. 三责
        v_tpl = tpl_entry['tpl'].get(tpl_limit, 0.0)
        details['三责险'] = v_tpl
        total_pure += v_tpl

        # 2. 车损 (手动/估算)
        details['车损险'] = che_sun_pure
        total_pure += che_sun_pure

        # 3. 司机
        v_driver = driver_limit * tpl_entry['driver']
        details['司机险'] = v_driver
        total_pure += v_driver

        # 4. 乘客
        v_passenger = passenger_limit * tpl_entry['passenger'] * (seat_count - 1)
        details['乘客险'] = v_passenger
        total_pure += v_passenger

        # 5. 节假日
        v_holiday = 0.0
        if holiday_doubling:
            hol_entry = next((e for e in reg_data['holiday'] if usage in e['usage'] and v_type in e['type']), None)
            if hol_entry: v_holiday = hol_entry['premiums'].get(tpl_limit, 0.0)
        details['节假日翻倍险'] = v_holiday
        total_pure += v_holiday

        # 6. 划痕
        v_scratch = 0.0
        if scratch_limit > 0:
            age_key = '<2yr' if car_age_years < 2 else '>=2yr'
            if car_price < 300000:
                price_key = '<30k'
            elif car_price < 500000:
                price_key = '30-50k'
            else:
                price_key = '>50k'
            key = f"{age_key}_{price_key}"
            scr_entry = next((e for e in reg_data['scratch'] if usage in e['usage'] and e['amount'] == scratch_limit),
                             None)
            if scr_entry: v_scratch = scr_entry['rates'].get(key, 0.0)
        details['划痕险'] = v_scratch
        total_pure += v_scratch

        # 汇总
        expense_ratio = 0.25
        benchmark = total_pure / (1 - expense_ratio)
        coef = ncd * traffic * auto_pricing
        final = benchmark * coef

        return {
                   '纯风险保费汇总': details,
                   '基准保费(不含税)': benchmark,
                   '调整系数': coef,
                   '最终保费': final
               }, None


# --- 网页界面逻辑 ---

@st.cache_resource
def get_calculator():
    current_dir = os.path.dirname(os.path.abspath(__file__))
    return ChinaAutoInsurance2020(current_dir)


calc = get_calculator()

# 侧边栏
with st.sidebar:
    st.header("🚗 车辆与投保信息")

    available_regions = list(calc.data.keys())
    if not available_regions:
        st.error("未检测到CSV数据文件！请确保文件在同目录下。")
        st.stop()

    region = st.selectbox("选择地区", available_regions,
                          index=available_regions.index('北京') if '北京' in available_regions else 0)

    # 动态获取车型
    sample_data = calc.data[region]['tpl']
    usages = list(set([d['usage'] for d in sample_data]))
    usage = st.selectbox("车辆性质", usages, index=0)
    types = list(set([d['type'] for d in sample_data if d['usage'] == usage]))
    v_type = st.selectbox("车辆种类", types, index=0)

    st.markdown("---")
    st.header("🛡️ 险种选择")

    # 车价与车龄 (移到上方，因为车损和划痕都需要)
    st.write("📝 **车辆价值信息**")
    car_price = st.number_input("新车购置价 (元)", min_value=0, value=150000, step=10000, help="影响车损险和划痕险费率")
    car_age = st.number_input("车龄 (年)", min_value=0, value=1)

    st.divider()

    # 1. 车损险 (新增)
    enable_che_sun = st.checkbox("投保机动车损失险 (车损)", value=True)
    che_sun_pure = 0.0
    if enable_che_sun:
        # 估算逻辑：车价 * 0.9% 作为纯风险保费 (折合基准保费约1.2%)
        estimated_pure = int(car_price * 0.009)
        st.info(f"💡 系统按车价0.9%估算纯保费，您可依据旧保单修改。")
        che_sun_pure = st.number_input("车损险基准纯风险保费 (元)", value=estimated_pure, step=100)

    # 2. 三责
    tpl_limit = st.selectbox("三责险保额", calc.tpl_limits, index=7)  # 默认200万
    holiday = st.checkbox("节假日限额翻倍", value=True)

    # 3. 座位
    col1, col2 = st.columns(2)
    with col1:
        seat_count = st.number_input("座位数", min_value=2, max_value=60, value=5)
    with col2:
        pass
    driver_limit = st.number_input("司机责任险保额(元)", value=10000, step=10000)
    pass_limit = st.number_input("乘客责任险保额(元/人)", value=10000, step=10000)

    # 4. 划痕
    scratch_amt = st.selectbox("划痕险保额", [0, 2000, 5000, 10000, 20000], index=1)

    st.markdown("---")
    st.header("📊 调整系数")
    ncd = st.slider("无赔款优待系数 (NCD)", 0.5, 1.5, 0.8, 0.1)
    traffic = st.slider("交通违法系数", 0.9, 1.5, 1.0, 0.1)
    pricing = st.slider("自主定价系数", 0.5, 1.5, 1.0, 0.01)

# 主界面
st.title("🚙 2020版车险商业险计算器 (完整版)")
st.markdown(f"当前计算地区：**{region}** | 车型：**{usage} - {v_type}** | 车价：**¥{car_price:,.0f}**")

if st.button("🚀 开始计算保费", type="primary", use_container_width=True):
    res, err = calc.calculate(
        region, usage, v_type, tpl_limit, driver_limit, pass_limit, seat_count,
        scratch_amt, car_age, car_price, holiday,
        che_sun_pure,  # 传入车损
        ncd, traffic, pricing
    )

    if err:
        st.error(err)
    else:
        # 显示结果
        c1, c2, c3 = st.columns(3)
        c1.metric("最终商业险保费", f"¥ {res['最终保费']:,.2f}")
        c2.metric("基准保费 (不含税)", f"¥ {res['基准保费(不含税)']:,.2f}")
        c3.metric("综合折扣率", f"{res['调整系数']:.2f}")

        st.markdown("### 📋 保费明细 (纯风险保费)")

        # 排序：让主要险种排前面
        detail_order = ['车损险', '三责险', '司机险', '乘客险', '节假日翻倍险', '划痕险']
        detail_data = {k: res['纯风险保费汇总'][k] for k in detail_order if res['纯风险保费汇总'].get(k, 0) > 0}

        # 转为DataFrame显示
        df_res = pd.DataFrame(list(detail_data.items()), columns=["险种", "基准纯风险保费"])
        df_res['基准纯风险保费'] = df_res['基准纯风险保费'].apply(lambda x: f"¥ {x:,.2f}")
        st.table(df_res)

        st.info(
            "注：\n1. 车损险费率因具体车型编码而异，此处为估算值，请以实际出单为准。\n2. 最终保费 = (纯风险保费 ÷ 0.75) × 调整系数")