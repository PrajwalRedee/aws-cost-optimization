"""
CloudWise Interactive Dashboard
Real-time cost visualization with Streamlit
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime
import os
import sys
import json

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Import our modules
from src.analyzer import CloudWiseAnalyzer
from src.security_auditor import SecurityAuditor
from src.auto_optimizer import AutoOptimizer
from src.utils import currency, percentage

# Page configuration
st.set_page_config(
    page_title="CloudWise Cost Intelligence",
    page_icon="☁️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 3rem;
        font-weight: bold;
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        text-align: center;
        padding: 1rem 0;
    }
    .metric-card {
        background-color: #f0f2f6;
        padding: 1.5rem;
        border-radius: 0.5rem;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    .stMetric {
        background-color: white;
        padding: 1rem;
        border-radius: 0.5rem;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
</style>
""", unsafe_allow_html=True)

# Title
st.markdown('<h1 class="main-header">CloudWise Cost Intelligence</h1>', unsafe_allow_html=True)
st.markdown("---")

# Sidebar
st.sidebar.title("Configuration")
region = st.sidebar.selectbox(
    "AWS Region",
    ["us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1", "ap-south-1"],
    index=0
)

refresh_interval = st.sidebar.slider(
    "Auto-refresh interval (seconds)",
    min_value=60,
    max_value=600,
    value=300,
    step=60
)

enable_auto_optimization = st.sidebar.checkbox(
    "Enable Auto-Optimization (DANGEROUS)",
    value=False,
    help="This will automatically stop idle instances and delete unused resources"
)

st.sidebar.markdown("---")
st.sidebar.markdown("### Quick Actions")

if st.sidebar.button("Refresh Analysis", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

if st.sidebar.button("Generate Report", use_container_width=True):
    st.info("Report generation triggered!")

st.sidebar.markdown("---")
st.sidebar.markdown("""
**CloudWise v1.0**  
Built for AWS Cost Optimization
""")

# Cache data for performance
@st.cache_data(ttl=refresh_interval)
def load_cost_data(region):
    analyzer = CloudWiseAnalyzer(region=region)
    return analyzer.analyze_all()

@st.cache_data(ttl=refresh_interval)
def load_security_data(region):
    auditor = SecurityAuditor(region=region)
    return auditor.audit_all()

# Load data
with st.spinner("Analyzing AWS resources..."):
    try:
        cost_data = load_cost_data(region)
        security_data = load_security_data(region)
        data_loaded = True
    except Exception as e:
        st.error(f"Failed to load data: {str(e)}")
        st.info("Make sure AWS credentials are configured: `aws configure`")
        data_loaded = False

if data_loaded:
    # Main metrics
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            label="Monthly Cost",
            value=currency(cost_data.get('total_monthly_cost', 0)),
            delta=None
        )
    
    with col2:
        savings = cost_data.get('potential_savings', 0)
        st.metric(
            label="Potential Savings",
            value=currency(savings),
            delta=f"-{savings:.0f}",
            delta_color="inverse"
        )
    
    with col3:
        if cost_data.get('total_monthly_cost', 0) > 0:
            savings_pct = (savings / cost_data['total_monthly_cost']) * 100
        else:
            savings_pct = 0
        st.metric(
            label="Savings Percentage",
            value=f"{savings_pct:.1f}%",
            delta=None
        )
    
    with col4:
        total_issues = sum(
            s.get('count', 0) for s in security_data.values() 
            if isinstance(s, dict) and 'count' in s
        )
        st.metric(
            label="Security Issues",
            value=total_issues,
            delta=f"{total_issues} findings",
            delta_color="inverse" if total_issues > 0 else "normal"
        )
    
    st.markdown("---")
    
    # Tabs for different views
    tab1, tab2, tab3, tab4 = st.tabs([
        "Cost Analysis", 
        "Security Audit", 
        "Auto-Optimize", 
        "Trends"
    ])
    
    # TAB 1: Cost Analysis
    with tab1:
        st.subheader("Cost Optimization Opportunities")
        
        findings = cost_data.get('findings', {})
        
        # Idle EC2 Instances
        if 'idle_ec2' in findings and findings['idle_ec2'].get('count', 0) > 0:
            with st.expander("Idle EC2 Instances", expanded=True):
                idle_ec2 = findings['idle_ec2']
                st.warning(f"Found {idle_ec2['count']} idle instances -> {currency(idle_ec2['total_savings'])}/mo savings")
                
                if idle_ec2.get('instances'):
                    df = pd.DataFrame(idle_ec2['instances'])
                    df = df[['instance_id', 'instance_type', 'name', 'cpu_avg', 'monthly_cost']]
                    df.columns = ['Instance ID', 'Type', 'Name', 'Avg CPU %', 'Monthly Cost']
                    st.dataframe(df, use_container_width=True)
                
                st.info("Recommendation: Stop or terminate these instances")
        
        # Unattached EBS Volumes
        if 'unattached_ebs' in findings and findings['unattached_ebs'].get('count', 0) > 0:
            with st.expander("Unattached EBS Volumes", expanded=True):
                volumes = findings['unattached_ebs']
                st.warning(f"Found {volumes['count']} unattached volumes -> {currency(volumes['total_savings'])}/mo savings")
                
                if volumes.get('volumes'):
                    df = pd.DataFrame(volumes['volumes'])
                    df = df[['volume_id', 'size_gb', 'volume_type', 'age_days', 'monthly_cost']]
                    df.columns = ['Volume ID', 'Size (GB)', 'Type', 'Age (days)', 'Monthly Cost']
                    st.dataframe(df, use_container_width=True)
                
                st.info("Recommendation: Create snapshots then delete volumes")
        
        # Old Snapshots
        if 'old_snapshots' in findings and findings['old_snapshots'].get('count', 0) > 0:
            with st.expander("Old EBS Snapshots"):
                snapshots = findings['old_snapshots']
                st.info(f"Found {snapshots['count']} old snapshots -> {currency(snapshots['total_savings'])}/mo savings")
                
                if snapshots.get('snapshots'):
                    df = pd.DataFrame(snapshots['snapshots'][:20])
                    st.dataframe(df, use_container_width=True)
        
        # Unused EIPs
        if 'unused_eips' in findings and findings['unused_eips'].get('count', 0) > 0:
            with st.expander("Unused Elastic IPs"):
                eips = findings['unused_eips']
                st.warning(f"Found {eips['count']} unused EIPs -> {currency(eips['total_savings'])}/mo savings")
                
                if eips.get('eips'):
                    df = pd.DataFrame(eips['eips'])
                    st.dataframe(df, use_container_width=True)
                
                st.info("Recommendation: Release unused Elastic IPs")
        
        # Savings Summary Chart
        st.subheader("Savings Breakdown")
        
        savings_data = []
        if 'idle_ec2' in findings:
            savings_data.append({'Category': 'Idle EC2', 'Savings': findings['idle_ec2'].get('total_savings', 0)})
        if 'unattached_ebs' in findings:
            savings_data.append({'Category': 'Unattached EBS', 'Savings': findings['unattached_ebs'].get('total_savings', 0)})
        if 'old_snapshots' in findings:
            savings_data.append({'Category': 'Old Snapshots', 'Savings': findings['old_snapshots'].get('total_savings', 0)})
        if 'unused_eips' in findings:
            savings_data.append({'Category': 'Unused EIPs', 'Savings': findings['unused_eips'].get('total_savings', 0)})
        
        if savings_data:
            df_savings = pd.DataFrame(savings_data)
            fig = px.bar(
                df_savings, 
                x='Category', 
                y='Savings',
                title='Potential Monthly Savings by Category',
                color='Savings',
                color_continuous_scale='Reds'
            )
            st.plotly_chart(fig, use_container_width=True)
    
    # TAB 2: Security Audit
    with tab2:
        st.subheader("Security Compliance Findings")
        
        # Public S3 Buckets
        if 'public_s3_buckets' in security_data:
            public_buckets = security_data['public_s3_buckets']
            if public_buckets.get('count', 0) > 0:
                st.error(f"{public_buckets['count']} Public S3 Buckets Found!")
                
                if public_buckets.get('buckets'):
                    df = pd.DataFrame(public_buckets['buckets'])
                    st.dataframe(df, use_container_width=True)
            else:
                st.success("No public S3 buckets found")
        
        # Unencrypted EBS
        if 'unencrypted_ebs' in security_data:
            unenc_ebs = security_data['unencrypted_ebs']
            if unenc_ebs.get('count', 0) > 0:
                st.warning(f"{unenc_ebs['count']} Unencrypted EBS Volumes")
                
                if unenc_ebs.get('volumes'):
                    df = pd.DataFrame(unenc_ebs['volumes'][:20])
                    st.dataframe(df, use_container_width=True)
            else:
                st.success("All EBS volumes are encrypted")
        
        # IAM Users Without MFA
        if 'iam_users_no_mfa' in security_data:
            no_mfa = security_data['iam_users_no_mfa']
            if no_mfa.get('count', 0) > 0:
                st.error(f"{no_mfa['count']} IAM Users Without MFA")
                
                if no_mfa.get('users'):
                    df = pd.DataFrame(no_mfa['users'])
                    st.dataframe(df, use_container_width=True)
            else:
                st.success("All IAM users have MFA enabled")
        
        # Open Security Groups
        if 'security_groups_open' in security_data:
            open_sg = security_data['security_groups_open']
            if open_sg.get('count', 0) > 0:
                st.error(f"{open_sg['count']} Security Groups with Open Access")
                
                if open_sg.get('security_groups'):
                    for sg in open_sg['security_groups'][:10]:
                        with st.expander(f"{sg['group_name']} ({sg['group_id']})"):
                            st.json(sg)
            else:
                st.success("No overly permissive security groups")
        
        # Security Score
        total_checks = len(security_data)
        passed_checks = sum(1 for v in security_data.values() if isinstance(v, dict) and v.get('count', 0) == 0)
        security_score = (passed_checks / total_checks * 100) if total_checks > 0 else 0
        
        st.metric(
            label="Security Score",
            value=f"{security_score:.0f}%",
            delta=f"{passed_checks}/{total_checks} checks passed"
        )
    
    # TAB 3: Auto-Optimization
    with tab3:
        st.subheader("Automated Cost Optimization")
        
        st.warning("CAUTION: Auto-optimization will modify your AWS resources!")
        
        if enable_auto_optimization:
            st.error("Auto-optimization is ENABLED")
            
            col1, col2 = st.columns(2)
            
            with col1:
                stop_instances = st.checkbox("Stop idle EC2 instances", value=False)
                delete_volumes = st.checkbox("Delete unattached EBS volumes", value=False)
                delete_snapshots = st.checkbox("Delete old snapshots", value=False)
            
            with col2:
                create_backup = st.checkbox("Create snapshots before deletion", value=True)
                send_notification = st.checkbox("Send SNS notification", value=True)
            
            if st.button("Run Auto-Optimization", type="primary"):
                with st.spinner("Running optimization..."):
                    try:
                        optimizer = AutoOptimizer(region=region, dry_run=False)
                        results = optimizer.optimize_all(cost_data)
                        
                        st.success(f"Optimization complete! Saved {currency(results['total_savings'])}/month")
                        
                        st.subheader("Actions Taken:")
                        df_actions = pd.DataFrame(results['actions_taken'])
                        st.dataframe(df_actions, use_container_width=True)
                        
                    except Exception as e:
                        st.error(f"Optimization failed: {str(e)}")
        else:
            st.info("Auto-optimization is disabled. Enable in sidebar to use this feature.")
            
            if st.button("Run Dry-Run Test", use_container_width=True):
                with st.spinner("Running dry-run..."):
                    optimizer = AutoOptimizer(region=region, dry_run=True)
                    results = optimizer.optimize_all(cost_data)
                    
                    st.info(f"Dry-run complete. Would save {currency(results['total_savings'])}/month")
                    
                    df_actions = pd.DataFrame(results['actions_taken'])
                    st.dataframe(df_actions, use_container_width=True)
    
    # TAB 4: Cost Trends
    with tab4:
        st.subheader("Cost Trends & Analytics")
        
        if 'cost_trends' in findings and 'daily_costs' in findings['cost_trends']:
            cost_trends = findings['cost_trends']
            
            df_daily = pd.DataFrame(cost_trends['daily_costs'])
            
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=df_daily['date'],
                y=df_daily['cost'],
                mode='lines+markers',
                name='Daily Cost',
                line=dict(color='#667eea', width=3),
                fill='tozeroy'
            ))
            
            fig.update_layout(
                title=f'Daily AWS Costs (Last {cost_trends["period_days"]} Days)',
                xaxis_title='Date',
                yaxis_title='Cost ($)',
                hovermode='x unified'
            )
            
            st.plotly_chart(fig, use_container_width=True)
            
            if 'top_services' in cost_trends:
                st.subheader("Top 10 Services by Cost")
                
                df_services = pd.DataFrame(cost_trends['top_services'])
                
                fig = px.pie(
                    df_services,
                    values='cost',
                    names='service',
                    title='Cost Distribution by Service',
                    hole=0.4
                )
                
                st.plotly_chart(fig, use_container_width=True)
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.metric("Total Cost (Period)", currency(cost_trends.get('total_cost_period', 0)))
            
            with col2:
                avg_daily = cost_trends.get('total_cost_period', 0) / cost_trends['period_days']
                st.metric("Avg Daily Cost", currency(avg_daily))
            
            with col3:
                projected_monthly = avg_daily * 30
                st.metric("Projected Monthly", currency(projected_monthly))
        else:
            st.info("Cost trend data not available. Enable AWS Cost Explorer API.")
    
    # Footer
    st.markdown("---")
    st.markdown(f"""
    <div style='text-align: center; color: #666;'>
        Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | 
        Region: {region} | 
        Account: {cost_data.get('account_id', 'unknown')}
    </div>
    """, unsafe_allow_html=True)

else:
    st.error("Unable to load dashboard. Please check AWS credentials and permissions.")
