import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# --- PAGE CONFIGURATION ---
st.set_page_config(
    page_title="SKS Investment Partners | Budget Simulator",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- CUSTOM CSS ---
st.markdown("""
    <style>
    .metric-card {
        background-color: #f9f9f9;
        border: 1px solid #e0e0e0;
        border-radius: 10px;
        padding: 15px;
    }
    div[data-testid="stExpander"] {
        background-color: #ffffff;
        border-radius: 5px;
    }
    </style>
    """, unsafe_allow_html=True)

# --- HELPER: TFSA ROOM CALCULATOR ---
def get_tfsa_cumulative_room(age):
    """Calculate cumulative TFSA room based on age and program history (Start 2009)."""
    current_year = 2024
    birth_year = current_year - age
    year_turned_18 = birth_year + 18
    
    # TFSA Limits History
    limits = {
        2009: 5000, 2010: 5000, 2011: 5000, 2012: 5000,
        2013: 5500, 2014: 5500, 
        2015: 10000, 
        2016: 5500, 2017: 5500, 2018: 5500, 
        2019: 6000, 2020: 6000, 2021: 6000, 2022: 6000,
        2023: 6500, 2024: 7000
    }
    
    total_room = 0
    for year in range(2009, 2025):
        if year >= year_turned_18:
            total_room += limits.get(year, 7000)
            
    return total_room

# --- HELPER: RRIF MINIMUM WITHDRAWAL RATES ---
def get_rrif_min_rate(age):
    """Returns the CRA minimum withdrawal factor for a given age (Start age 65 for sim)."""
    if age < 65: return 0.0
    
    rates = {
        65: 0.0400, 66: 0.0417, 67: 0.0435, 68: 0.0455, 69: 0.0476,
        70: 0.0500, 71: 0.0528, 72: 0.0540, 73: 0.0553, 74: 0.0567,
        75: 0.0582, 76: 0.0598, 77: 0.0617, 78: 0.0636, 79: 0.0658,
        80: 0.0682, 81: 0.0708, 82: 0.0738, 83: 0.0771, 84: 0.0808,
        85: 0.0851, 86: 0.0899, 87: 0.0955, 88: 0.1021, 89: 0.1099,
        90: 0.1192, 91: 0.1306, 92: 0.1449, 93: 0.1634, 94: 0.1879,
        95: 0.2000
    }
    return rates.get(age, 0.20) # Cap at 20% for 95+

# --- CANADIAN TAX ENGINE (2024 Estimates) ---
class TaxCalculator:
    def __init__(self):
        # 2024 Federal Brackets
        self.fed_brackets = [
            (55867, 0.15),
            (111733, 0.205),
            (173205, 0.26),
            (246752, 0.29),
            (float('inf'), 0.33)
        ]
        
        # Simplified Provincial Brackets (2024 Estimates)
        self.prov_brackets = {
            "Ontario": [(51446, 0.0505), (102894, 0.0915), (150000, 0.1116), (220000, 0.1216), (float('inf'), 0.1316)],
            "British Columbia": [(47937, 0.0506), (95875, 0.077), (110076, 0.105), (133664, 0.1229), (float('inf'), 0.147)],
            "Alberta": [(148269, 0.10), (177922, 0.12), (237230, 0.13), (355845, 0.14), (float('inf'), 0.15)],
            "Quebec": [(51780, 0.14), (103545, 0.19), (126000, 0.24), (float('inf'), 0.2575)], 
            "Other (Avg)": [(50000, 0.09), (100000, 0.12), (float('inf'), 0.15)]
        }
        
        self.basic_personal_amount_fed = 15705

    def calculate_tax(self, income, province, bracket_scale=1.0):
        if income <= 0: return 0, 0, 0
        
        scaled_fed = [(threshold * bracket_scale, rate) for threshold, rate in self.fed_brackets]
        scaled_prov = [(threshold * bracket_scale, rate) for threshold, rate in self.prov_brackets.get(province, self.prov_brackets["Other (Avg)"])]
        
        def get_tax(amount, brackets):
            tax = 0
            previous_cap = 0
            for cap, rate in brackets:
                if amount > previous_cap:
                    taxable_chunk = min(amount, cap) - previous_cap
                    tax += taxable_chunk * rate
                    previous_cap = cap
                else:
                    break
            return tax

        fed_tax = get_tax(income, scaled_fed)
        fed_credit = (self.basic_personal_amount_fed * bracket_scale) * 0.15
        fed_tax = max(0, fed_tax - fed_credit)
        
        prov_tax = get_tax(income, scaled_prov)
        
        total_tax = fed_tax + prov_tax
        return total_tax, fed_tax, prov_tax

# Initialize Engine
tax_engine = TaxCalculator()

# --- HELPER FUNCTION FOR INCOME SECTION ---
def render_income_inputs(key_suffix, label_prefix, province, default_income):
    st.markdown(f"**{label_prefix} Financials**")
    gross_inc = st.number_input(f"{label_prefix} Gross Income", 0, 2000000, default_income, step=5000, key=f"gross_{key_suffix}")
    
    growth_rate = st.slider(f"{label_prefix} Income Growth (%)", 0.0, 10.0, 2.0, 0.1, key=f"growth_{key_suffix}") / 100.0
    
    rrsp_lim = min(gross_inc * 0.18, 31560)
    default_rrsp = int(rrsp_lim) if rrsp_lim > 0 else 0
    
    rrsp_cont = st.number_input(f"{label_prefix} RRSP Cont.", 0, int(rrsp_lim) if rrsp_lim > 0 else 0, default_rrsp, step=500, key=f"rrsp_{key_suffix}", help=f"Max Room: ${rrsp_lim:,.0f}")
    
    taxable_inc_no_rrsp = gross_inc
    taxable_inc_with_rrsp = gross_inc - rrsp_cont
    
    tax_initial_total, tax_initial_fed, tax_initial_prov = tax_engine.calculate_tax(taxable_inc_no_rrsp, province)
    tax_final_total, _, _ = tax_engine.calculate_tax(taxable_inc_with_rrsp, province)
    
    tax_ref = tax_initial_total - tax_final_total
    
    tfsa_annual_limit = 7000
    tfsa_cont = st.number_input(f"{label_prefix} TFSA Cont.", 0, 100000, tfsa_annual_limit, step=500, key=f"tfsa_{key_suffix}", help="Contributed from after-tax cash.")
    
    if tfsa_cont > tfsa_annual_limit * 2:
        st.caption(f"⚠️ Note: High TFSA contrib. Ensure you have room.")

    return gross_inc, growth_rate, rrsp_cont, tfsa_cont, tax_initial_fed, tax_initial_prov, tax_ref

# --- SIDEBAR INPUTS ---
st.sidebar.title("🇨🇦 Canadian Budget Sim")

st.sidebar.header("1. Household Profile")
province = st.sidebar.selectbox("Province of Residence", ["Ontario", "British Columbia", "Alberta", "Quebec", "Other (Avg)"])
has_spouse = st.sidebar.checkbox("Include Spouse/Partner?", value=True)

st.sidebar.header("2. Income & Taxes")

with st.sidebar.expander("👤 Person 1 (Primary)", expanded=True):
    p1_gross, p1_growth, p1_rrsp, p1_tfsa_cont, p1_fed_tax, p1_prov_tax, p1_refund = render_income_inputs("p1", "Person 1", province, 300000)

p2_gross, p2_growth, p2_rrsp, p2_tfsa_cont, p2_fed_tax, p2_prov_tax, p2_refund = 0, 0.0, 0, 0, 0, 0, 0

if has_spouse:
    with st.sidebar.expander("👥 Person 2 (Spouse)", expanded=True):
        p2_gross, p2_growth, p2_rrsp, p2_tfsa_cont, p2_fed_tax, p2_prov_tax, p2_refund = render_income_inputs("p2", "Person 2", province, 100000)

# Aggregations for Waterfall
total_gross = p1_gross + p2_gross
total_fed_tax = p1_fed_tax + p2_fed_tax
total_prov_tax = p1_prov_tax + p2_prov_tax
total_net_pay_initial = total_gross - total_fed_tax - total_prov_tax 

total_rrsp_cont = p1_rrsp + p2_rrsp
total_rrsp_refund = p1_refund + p2_refund
total_tfsa_cont = p1_tfsa_cont + p2_tfsa_cont

# Final Disposable Calculation
disposable_income = total_net_pay_initial - total_rrsp_cont + total_rrsp_refund - total_tfsa_cont
monthly_disposable = disposable_income / 12

st.sidebar.markdown("---")
st.sidebar.markdown("#### 💰 Annual Cash Flow")

st.sidebar.markdown(f"""
<div style="background-color: #e8f5e9; padding: 12px; border-radius: 5px; font-size: 0.9rem;">
    <div style="display:flex; justify-content:space-between; margin-bottom:4px;">
        <span>Total Income:</span>
        <span>${total_gross:,.0f}</span>
    </div>
    <div style="display:flex; justify-content:space-between; color:#d32f2f; font-size:0.85em;">
        <span>Federal Tax:</span>
        <span>-${total_fed_tax:,.0f}</span>
    </div>
    <div style="display:flex; justify-content:space-between; color:#d32f2f; font-size:0.85em; border-bottom:1px solid #ccc; padding-bottom:4px; margin-bottom:4px;">
        <span>Provincial Tax:</span>
        <span>-${total_prov_tax:,.0f}</span>
    </div>
    <div style="display:flex; justify-content:space-between; font-weight:bold; margin-bottom:8px;">
        <span>Net Pay:</span>
        <span>${total_net_pay_initial:,.0f}</span>
    </div>
    <div style="display:flex; justify-content:space-between; color:#f57c00;">
        <span>RRSP Contribution:</span>
        <span>-${total_rrsp_cont:,.0f}</span>
    </div>
    <div style="display:flex; justify-content:space-between; color:#388e3c;">
        <span>RRSP Refund:</span>
        <span>+${total_rrsp_refund:,.0f}</span>
    </div>
    <div style="display:flex; justify-content:space-between; color:#1976d2; border-bottom:1px solid #ccc; padding-bottom:4px; margin-bottom:4px;">
        <span>TFSA Contribution:</span>
        <span>-${total_tfsa_cont:,.0f}</span>
    </div>
    <div style="display:flex; justify-content:space-between; font-weight:bold; font-size:1.1em; color:#2e7d32;">
        <span>Disposable Income:</span>
        <span>${disposable_income:,.0f}</span>
    </div>
    <div style="text-align:right; font-size:0.9em; color:#666; margin-top:4px;">
        <em>${monthly_disposable:,.0f} / month</em>
    </div>
</div>
""", unsafe_allow_html=True)

st.sidebar.header("3. Household Expenses")
st.sidebar.caption("🏠 **Housing & Living**")

col_exp1, col_exp2 = st.sidebar.columns(2)

rent = col_exp1.number_input("Rent/Mortgage", 0, 50000, 6000)
prop_tax = col_exp2.number_input("Property Tax", 0, 5000, 100)
muni_tax = col_exp1.number_input("Municipal/School Tax", 0, 5000, 100)
home_ins = col_exp2.number_input("Home Insurance", 0, 2000, 250)
maintenance = col_exp1.number_input("Maintenance/Repairs", 0, 5000, 600)
utilities = col_exp2.number_input("Utilities/Internet", 0, 5000, 400)
groceries = col_exp1.number_input("Groceries", 0, 5000, 1000)
car = col_exp2.number_input("Car/Transport", 0, 5000, 1000)
vacation_annual = col_exp1.number_input("Vacation (Annual)", 0, 100000, 10000)
misc = col_exp2.number_input("Misc / Lifestyle", 0, 20000, 1000)
vacation_monthly = vacation_annual / 12

st.sidebar.caption("👶 **Children & Education**")
num_kids = st.sidebar.number_input("Number of Children", 0, 10, 0)
kid_ages = []

if num_kids > 0:
    st.sidebar.markdown("###### Child Ages")
    kid_cols = st.sidebar.columns(min(num_kids, 3)) 
    for i in range(num_kids):
        with kid_cols[i % 3]:
            age = st.number_input(f"Child {i+1}", 0, 25, 5, key=f"kid_age_{i}")
            kid_ages.append(age)

    st.sidebar.markdown("###### Expenses (Per Child)")
else:
    st.sidebar.caption("No children selected. Expenses below will be ignored.")

kid_c1, kid_c2 = st.sidebar.columns(2)
kid_school_start_age = kid_c1.number_input("School Start Age", 0, 18, 4, help="Age when tuition expenses begin")
kid_camp_start_age = kid_c2.number_input("Camp Start Age", 0, 18, 6, help="Age when camp expenses begin")
kid_school_annual = kid_c1.number_input("Tuition (Annual/Child)", 0, 100000, 10000)
kid_camp_annual = kid_c2.number_input("Summer Camp (Annual/Child)", 0, 20000, 1000)
kid_activ_monthly = kid_c1.number_input("Activities (Mo/Child)", 0, 5000, 200)
kid_gen_monthly = kid_c2.number_input("Clothes/Misc (Mo/Child)", 0, 5000, 200)

# Pre-calc for sidebar display
kids_school_eligible = sum(1 for age in kid_ages if kid_school_start_age <= age < 18)
kids_camp_eligible = sum(1 for age in kid_ages if kid_camp_start_age <= age < 18)
kids_gen_eligible = sum(1 for age in kid_ages if age < 18)

monthly_kid_spend_yr1 = (kids_school_eligible * kid_school_annual/12) + \
                        (kids_camp_eligible * kid_camp_annual/12) + \
                        (kids_gen_eligible * (kid_activ_monthly + kid_gen_monthly))

monthly_base_spend = rent + prop_tax + muni_tax + home_ins + maintenance + utilities + groceries + car + vacation_monthly + misc
monthly_spend_total = monthly_base_spend + monthly_kid_spend_yr1
annual_spend_total = monthly_spend_total * 12

surplus_cash = disposable_income - annual_spend_total
monthly_surplus = surplus_cash / 12
total_annual_invested = surplus_cash + total_rrsp_cont + total_tfsa_cont

st.sidebar.markdown(f"""
<div style="background-color:#fff3e0; padding:12px; border-radius:5px; font-size:0.9rem;">
    <div style="display:flex; justify-content:space-between; font-weight:bold; margin-bottom:8px; color:#2e7d32;">
        <span>Monthly Available:</span>
        <span>${monthly_disposable:,.0f}</span>
    </div>
    <div style="display:flex; justify-content:space-between; color:#d32f2f; margin-bottom:4px;">
        <span>Base Living:</span>
        <span>-${monthly_base_spend:,.0f}</span>
    </div>
    <div style="display:flex; justify-content:space-between; color:#e64a19; border-bottom:1px solid #ccc; padding-bottom:4px; margin-bottom:4px;">
        <span>Kids (Year 1):</span>
        <span>-${monthly_kid_spend_yr1:,.0f}</span>
    </div>
    <div style="display:flex; justify-content:space-between; font-weight:bold; font-size:1.1em; color:#1565c0; margin-top:5px;">
        <span>Monthly Surplus:</span>
        <span>${monthly_surplus:,.0f}</span>
    </div>
    <div style="text-align:right; font-size:0.85em; color:#666; margin-top:4px;">
        <em>Annual Surplus: ${surplus_cash:,.0f}</em>
    </div>
    <hr style="margin:8px 0; border-color:#ccc;">
    <div style="font-size:0.85em; color:#333;">
        <strong>Total Wealth Growth (Year 1):</strong><br>
        <span style="color:green; font-size:1.1em; font-weight:bold;">${total_annual_invested:,.0f}</span>
        <br><small>(Surplus + RRSP + TFSA)</small>
    </div>
</div>
""", unsafe_allow_html=True)

if surplus_cash < 0:
    st.sidebar.error(f"⚠️ Monthly Deficit: -${abs(monthly_surplus):,.0f}")

# 5. ASSETS & ASSUMPTIONS
st.sidebar.header("4. Portfolio & Goals")
current_age = st.sidebar.number_input("Current Age (Youngest)", 18, 90, 30)
retirement_age = st.sidebar.number_input("Target Retirement Age", current_age+1, 90, 55)

# --- ASSET BUCKETS INPUT ---
st.sidebar.markdown("---")
st.sidebar.markdown("#### 🏦 Current Balances")

p1_tfsa_room = get_tfsa_cumulative_room(current_age)
with st.sidebar.expander("Person 1 Assets", expanded=True):
    p1_curr_tfsa = st.number_input("P1 TFSA Balance", 0, int(p1_tfsa_room), 0, step=1000, help=f"Max: {p1_tfsa_room:,.0f}")
    p1_curr_rrsp = st.number_input("P1 RRSP Balance", 0, 2000000, 50000, step=5000)
    p1_curr_nreg = st.number_input("P1 Non-Reg Balance", 0, 5000000, 0, step=5000)

p2_curr_tfsa, p2_curr_rrsp, p2_curr_nreg = 0, 0, 0
if has_spouse:
    p2_tfsa_room = get_tfsa_cumulative_room(current_age)
    with st.sidebar.expander("Person 2 Assets", expanded=True):
        p2_curr_tfsa = st.number_input("P2 TFSA Balance", 0, int(p2_tfsa_room), 0, step=1000, help=f"Max: {p2_tfsa_room:,.0f}")
        p2_curr_rrsp = st.number_input("P2 RRSP Balance", 0, 2000000, 0, step=5000)
        p2_curr_nreg = st.number_input("P2 Non-Reg Balance", 0, 5000000, 0, step=5000)

start_bal_p1_tfsa = p1_curr_tfsa
start_bal_p2_tfsa = p2_curr_tfsa
start_bal_p1_rrsp = p1_curr_rrsp
start_bal_p2_rrsp = p2_curr_rrsp
start_bal_p1_nreg = p1_curr_nreg
start_bal_p2_nreg = p2_curr_nreg

current_assets_total = start_bal_p1_tfsa + start_bal_p2_tfsa + start_bal_p1_rrsp + start_bal_p2_rrsp + start_bal_p1_nreg + start_bal_p2_nreg
st.sidebar.metric("Total Invested Assets", f"${current_assets_total:,.0f}")

with st.sidebar.expander("Market Assumptions"):
    roi = st.slider("Return (%)", 1.0, 12.0, 6.0, 0.1) / 100
    inflation = st.slider("Inflation (%)", 0.0, 10.0, 2.0, 0.1) / 100
    swr = st.slider("Safe Withdrawal Rate (%)", 2.0, 5.0, 4.0, 0.1) / 100

# --- SIMULATION ENGINE ---
def run_simulation():
    results = []
    age = current_age
    
    # Individual Asset Buckets
    b_p1_tfsa = start_bal_p1_tfsa
    b_p2_tfsa = start_bal_p2_tfsa
    b_p1_rrsp = start_bal_p1_rrsp
    b_p2_rrsp = start_bal_p2_rrsp
    b_p1_nreg = start_bal_p1_nreg
    b_p2_nreg = start_bal_p2_nreg
    
    # Initialize Granular Expenses (Annualized)
    sim_rent = rent * 12
    sim_prop_tax = prop_tax * 12
    sim_muni_tax = muni_tax * 12
    sim_home_ins = home_ins * 12
    sim_maintenance = maintenance * 12
    sim_utilities = utilities * 12
    sim_groceries = groceries * 12
    sim_car = car * 12
    sim_vacation = vacation_annual
    sim_misc = misc * 12

    sim_unit_tuition = kid_school_annual
    sim_unit_camp = kid_camp_annual
    sim_unit_extras = (kid_activ_monthly + kid_gen_monthly) * 12

    # Income Trackers
    curr_p1_gross = p1_gross
    curr_p2_gross = p2_gross
    curr_p1_rrsp = p1_rrsp
    curr_p2_rrsp = p2_rrsp
    curr_p1_tfsa = p1_tfsa_cont
    curr_p2_tfsa = p2_tfsa_cont
    
    fi_achieved = False
    fi_age = None
    
    while age <= 95:
        yr_p1_work = 0
        yr_p2_work = 0
        yr_p1_rrif = 0
        yr_p2_rrif = 0
        yr_p1_tax = 0
        yr_p2_tax = 0
        yr_p1_refund = 0
        yr_p2_refund = 0
        yr_p1_rrsp_cont = 0
        yr_p2_rrsp_cont = 0
        
        bracket_scale = (1 + inflation)**(age - current_age)
        
        # -- INCOME & TAX CALCULATION --
        if age < retirement_age:
            # WORKING
            yr_p1_work = curr_p1_gross
            yr_p2_work = curr_p2_gross
            yr_p1_rrsp_cont = curr_p1_rrsp
            yr_p2_rrsp_cont = curr_p2_rrsp
            
            # Tax P1
            p1_tax_init, _, _ = tax_engine.calculate_tax(yr_p1_work, province, bracket_scale)
            p1_tax_final, _, _ = tax_engine.calculate_tax(yr_p1_work - yr_p1_rrsp_cont, province, bracket_scale)
            yr_p1_tax = p1_tax_init
            yr_p1_refund = p1_tax_init - p1_tax_final
            
            # Tax P2
            if has_spouse:
                p2_tax_init, _, _ = tax_engine.calculate_tax(yr_p2_work, province, bracket_scale)
                p2_tax_final, _, _ = tax_engine.calculate_tax(yr_p2_work - yr_p2_rrsp_cont, province, bracket_scale)
                yr_p2_tax = p2_tax_init
                yr_p2_refund = p2_tax_init - p2_tax_final

        else:
            # RETIREMENT - RRIF MINIMUMS
            if age >= 65:
                rate = get_rrif_min_rate(age)
                yr_p1_rrif = b_p1_rrsp * rate
                if has_spouse:
                    yr_p2_rrif = b_p2_rrsp * rate
            
            # Tax on RRIF (Simple: no other income assumed for retirement phase tax calc here)
            yr_p1_tax, _, _ = tax_engine.calculate_tax(yr_p1_rrif, province, bracket_scale)
            yr_p2_tax, _, _ = tax_engine.calculate_tax(yr_p2_rrif, province, bracket_scale)

        # 2. EXPENSES
        total_base_spend = sim_rent + sim_prop_tax + sim_muni_tax + sim_home_ins + sim_maintenance + sim_utilities + sim_groceries + sim_car + sim_vacation + sim_misc
        
        years_passed = age - current_age
        yr_kid_tuition = 0
        yr_kid_camp = 0
        yr_kid_extras = 0
        
        for k_age in kid_ages:
            curr_k_age = k_age + years_passed
            if curr_k_age < 18:
                yr_kid_extras += sim_unit_extras
                if curr_k_age >= kid_school_start_age:
                    yr_kid_tuition += sim_unit_tuition
                if curr_k_age >= kid_camp_start_age:
                    yr_kid_camp += sim_unit_camp

        total_kid_spend = yr_kid_tuition + yr_kid_camp + yr_kid_extras
        total_annual_spend = total_base_spend + total_kid_spend
        
        # 3. CASH FLOW LOGIC
        
        # Net Cash IN (Post-Tax)
        # Working: (Gross - Tax - RRSP) + Refund
        # Retired: (RRIF - Tax)
        if age < retirement_age:
            p1_net_in = (yr_p1_work - yr_p1_tax - yr_p1_rrsp_cont) + yr_p1_refund
            p2_net_in = (yr_p2_work - yr_p2_tax - yr_p2_rrsp_cont) + yr_p2_refund
        else:
            p1_net_in = yr_p1_rrif - yr_p1_tax
            p2_net_in = yr_p2_rrif - yr_p2_tax
            
        total_net_cash_in = p1_net_in + p2_net_in
        
        # Surplus / Deficit
        surplus = total_net_cash_in - total_annual_spend
        
        # Allocation Variables
        p1_tfsa_flow = 0
        p2_tfsa_flow = 0
        p1_nreg_flow = 0
        p2_nreg_flow = 0
        p1_rrsp_flow = yr_p1_rrsp_cont # Already deducted from cash
        p2_rrsp_flow = yr_p2_rrsp_cont
        
        if age < retirement_age:
            # -- ACCUMULATION -- 
            # Apply RRSP contributions (already set in flow vars)
            b_p1_rrsp += p1_rrsp_flow
            b_p2_rrsp += p2_rrsp_flow
            
            if surplus > 0:
                # 1. Fill TFSA P1
                can_cont_p1 = curr_p1_tfsa
                p1_tfsa_flow = min(surplus, can_cont_p1)
                surplus -= p1_tfsa_flow
                
                # 2. Fill TFSA P2
                if has_spouse and surplus > 0:
                    can_cont_p2 = curr_p2_tfsa
                    p2_tfsa_flow = min(surplus, can_cont_p2)
                    surplus -= p2_tfsa_flow
                    
                # 3. Non-Reg (Split 50/50 if spouse)
                if has_spouse:
                    p1_nreg_flow = surplus / 2
                    p2_nreg_flow = surplus / 2
                else:
                    p1_nreg_flow = surplus
            else:
                # Deficit -> Debt (Negative Non-Reg P1)
                p1_nreg_flow = surplus 

            # Apply Flows
            b_p1_tfsa += p1_tfsa_flow
            b_p2_tfsa += p2_tfsa_flow
            b_p1_nreg += p1_nreg_flow
            b_p2_nreg += p2_nreg_flow
            
        else:
            # -- DECUMULATION --
            # RRIF mandatory amounts are already "withdrawn" from balance logic?
            # Wait, we calculated `yr_p1_rrif` based on rate * balance.
            # We MUST deduct this from the balance now.
            b_p1_rrsp -= yr_p1_rrif
            b_p2_rrsp -= yr_p2_rrif
            
            if surplus > 0:
                # Reinvest RRIF surplus into Non-Reg
                if has_spouse:
                    b_p1_nreg += surplus / 2
                    b_p2_nreg += surplus / 2
                else:
                    b_p1_nreg += surplus
            else:
                # Deficit -> Drawdown
                shortfall = abs(surplus)
                
                # 1. TFSA (Proportional Draw)
                total_tfsa = b_p1_tfsa + b_p2_tfsa
                if total_tfsa > 0 and shortfall > 0:
                    draw = min(total_tfsa, shortfall)
                    # Split based on balance ratio
                    p1_share = b_p1_tfsa / total_tfsa
                    p1_draw = draw * p1_share
                    p2_draw = draw * (1 - p1_share)
                    
                    b_p1_tfsa -= p1_draw
                    b_p2_tfsa -= p2_draw
                    
                    # Record negative flow for table? 
                    # Or just track balances. Table shows "TFSA Cont", maybe we show net change?
                    # For simplicity, "TFSA Cont" col will be 0 in retirement.
                    shortfall -= draw
                
                # 2. Non-Reg (Proportional Draw)
                total_nreg = b_p1_nreg + b_p2_nreg
                if total_nreg > 0 and shortfall > 0:
                    draw = min(total_nreg, shortfall)
                    p1_share = b_p1_nreg / total_nreg
                    p1_draw = draw * p1_share
                    p2_draw = draw * (1 - p1_share)
                    
                    b_p1_nreg -= p1_draw
                    b_p2_nreg -= p2_draw
                    shortfall -= draw
                    
                # 3. RRSP Excess (Proportional Draw)
                total_rrsp = b_p1_rrsp + b_p2_rrsp
                if total_rrsp > 0 and shortfall > 0:
                    # Gross up shortfall (assume 30% tax on excess)
                    gross_needed = shortfall / 0.7
                    draw = min(total_rrsp, gross_needed)
                    
                    p1_share = b_p1_rrsp / total_rrsp
                    p1_draw = draw * p1_share
                    p2_draw = draw * (1 - p1_share)
                    
                    b_p1_rrsp -= p1_draw
                    b_p2_rrsp -= p2_draw
                    
                    # Add to taxable income log for display
                    yr_p1_rrif += p1_draw
                    yr_p2_rrif += p2_draw
                    # Add tax log
                    yr_p1_tax += p1_draw * 0.3
                    yr_p2_tax += p2_draw * 0.3

        # 4. GROWTH
        # Apply ROI
        b_p1_rrsp *= (1 + roi)
        b_p2_rrsp *= (1 + roi)
        b_p1_tfsa *= (1 + roi)
        b_p2_tfsa *= (1 + roi)
        b_p1_nreg *= (1 + roi)
        b_p2_nreg *= (1 + roi)
        
        # Prevent negative dust
        b_p1_nreg = max(0, b_p1_nreg)
        b_p2_nreg = max(0, b_p2_nreg)
        
        total_assets = b_p1_rrsp + b_p2_rrsp + b_p1_tfsa + b_p2_tfsa + b_p1_nreg + b_p2_nreg
        passive_income = total_assets * swr
        
        is_fi = passive_income >= total_annual_spend
        if is_fi and not fi_achieved:
            fi_achieved = True
            fi_age = age

        # 5. LOGGING
        results.append({
            "Age": age,
            # Income
            "P1 Employment": round(yr_p1_work, 0),
            "P2 Employment": round(yr_p2_work, 0),
            "P1 RRIF/Pension": round(yr_p1_rrif, 0),
            "P2 RRIF/Pension": round(yr_p2_rrif, 0),
            "Total Income": round(yr_p1_work + yr_p2_work + yr_p1_rrif + yr_p2_rrif, 0),
            # Tax
            "Total Tax": round(yr_p1_tax + yr_p2_tax, 0),
            # Expenses
            "Total Spend": round(total_annual_spend, 0),
            "Net Cash In": round(total_net_cash_in, 0), # Disposable
            # Balances
            "P1 TFSA": round(b_p1_tfsa, 0),
            "P2 TFSA": round(b_p2_tfsa, 0),
            "P1 RRSP": round(b_p1_rrsp, 0),
            "P2 RRSP": round(b_p2_rrsp, 0),
            "P1 Non-Reg": round(b_p1_nreg, 0),
            "P2 Non-Reg": round(b_p2_nreg, 0),
            "Total Assets": round(total_assets, 0),
            "Passive Income": round(passive_income, 0),
        })
        
        # 6. NEXT YEAR
        if age < retirement_age:
            curr_p1_gross *= (1 + p1_growth)
            curr_p2_gross *= (1 + p2_growth)
            curr_p1_rrsp *= (1 + p1_growth)
            curr_p2_rrsp *= (1 + p2_growth)
            curr_p1_tfsa *= (1 + inflation)
            curr_p2_tfsa *= (1 + inflation)
        
        sim_rent *= (1 + inflation)
        sim_prop_tax *= (1 + inflation)
        sim_muni_tax *= (1 + inflation)
        sim_home_ins *= (1 + inflation)
        sim_maintenance *= (1 + inflation)
        sim_utilities *= (1 + inflation)
        sim_groceries *= (1 + inflation)
        sim_car *= (1 + inflation)
        sim_vacation *= (1 + inflation)
        sim_misc *= (1 + inflation)
        sim_unit_tuition *= (1 + inflation)
        sim_unit_camp *= (1 + inflation)
        sim_unit_extras *= (1 + inflation)
        
        age += 1
        
    return pd.DataFrame(results), fi_age

df, fi_age = run_simulation()

# --- DASHBOARD ---
st.title("SKS Investment Partners Budget Simulator")

col1, col2, col3 = st.columns(3)

nw_ret = df[df['Age'] == retirement_age]['Total Assets'].values[0]
col1.metric("Net Worth at Retirement", f"${nw_ret:,.0f}")

if fi_age:
    delta = fi_age - current_age
    col2.metric("FI Age", f"{fi_age}", f"{delta} years away")
else:
    col2.metric("FI Age", "Never", "Deficit")

passive_ret = df[df['Age'] == retirement_age]['Passive Income'].values[0]
col3.metric(f"Passive Income (Age {retirement_age})", f"${passive_ret:,.0f}")

st.divider()

tab1, tab2, tab3 = st.tabs(["📈 Wealth Projection", "🧾 Tax & Budget Detail", "🔢 Data"])

with tab1:
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    
    # Stacked Assets
    fig.add_trace(go.Scatter(x=df['Age'], y=df['P1 Non-Reg'], name="P1 Non-Reg", stackgroup='one', fillcolor='#BDBDBD', line=dict(width=0)), secondary_y=False)
    fig.add_trace(go.Scatter(x=df['Age'], y=df['P2 Non-Reg'], name="P2 Non-Reg", stackgroup='one', fillcolor='#9E9E9E', line=dict(width=0)), secondary_y=False)
    
    fig.add_trace(go.Scatter(x=df['Age'], y=df['P1 TFSA'], name="P1 TFSA", stackgroup='one', fillcolor='#90CAF9', line=dict(width=0)), secondary_y=False)
    fig.add_trace(go.Scatter(x=df['Age'], y=df['P2 TFSA'], name="P2 TFSA", stackgroup='one', fillcolor='#42A5F5', line=dict(width=0)), secondary_y=False)
    
    fig.add_trace(go.Scatter(x=df['Age'], y=df['P1 RRSP'], name="P1 RRSP", stackgroup='one', fillcolor='#A5D6A7', line=dict(width=0)), secondary_y=False)
    fig.add_trace(go.Scatter(x=df['Age'], y=df['P2 RRSP'], name="P2 RRSP", stackgroup='one', fillcolor='#66BB6A', line=dict(width=0)), secondary_y=False)
    
    # Spend Line
    fig.add_trace(go.Scatter(
        x=df['Age'], y=df['Total Spend'], 
        name="Cost of Living", line=dict(color='#E53935', dash='dot', width=2)
    ), secondary_y=True)
    
    fig.add_vline(x=retirement_age, line_dash="dash", annotation_text="Retirement")
    
    fig.update_layout(title="Detailed Asset Composition", hovermode="x unified")
    fig.update_yaxes(title_text="Assets ($)", secondary_y=False)
    fig.update_yaxes(title_text="Cash Flow ($)", secondary_y=True)
    
    st.plotly_chart(fig, use_container_width=True)

with tab2:
    st.subheader("Household Annual Snapshot")
    # ... (Existing static snapshot view code) ...
    inc_col1, inc_col2 = st.columns(2)
    with inc_col1:
        st.markdown(f"**Person 1**")
        st.write(f"Gross: ${p1_gross:,.0f}")
        st.write(f"RRSP: ${p1_rrsp:,.0f}")
        st.write(f"TFSA: ${p1_tfsa_cont:,.0f}")
    with inc_col2:
        if has_spouse:
            st.markdown(f"**Person 2**")
            st.write(f"Gross: ${p2_gross:,.0f}")
            st.write(f"RRSP: ${p2_rrsp:,.0f}")
            st.write(f"TFSA: ${p2_tfsa_cont:,.0f}")
            
    st.success(f"**Total Annual Wealth Addition: ${total_annual_invested:,.0f}**")

with tab3:
    table_df = df.set_index("Age")
    st.dataframe(
        table_df.style.format("${:,.0f}"), 
        use_container_width=True,
        column_order=[
            "P1 Employment", "P2 Employment", "P1 RRIF/Pension", "P2 RRIF/Pension", "Total Income",
            "Total Tax", 
            "Total Spend", 
            "Net Cash In", 
            "P1 TFSA", "P2 TFSA", "P1 RRSP", "P2 RRSP", "P1 Non-Reg", "P2 Non-Reg",
            "Total Assets"
        ]
    )
    csv = df.to_csv(index=False).encode('utf-8')
    st.download_button("Download CSV", csv, "can_wealth_sim.csv", "text/csv")

st.divider()
st.caption("""
**Disclaimer:** This simulator is intended for educational and informational purposes only and does not constitute financial, tax, or legal advice. 
The projections generated are hypothetical, based on user-provided assumptions, and do not guarantee future results. 
Actual investment returns, inflation, and tax rates will vary over time and market conditions. 
SKS Investment Partners assumes no liability for decisions made based on this tool. 
Users are strongly advised to consult with a qualified professional advisor before making specific financial decisions.
""")