import streamlit as st

st.set_page_config(
    page_title="SQL Query Assistant",
    page_icon="🔍",
    layout="wide"
)

import os
import re
import google.generativeai as genai
import certifi
from urllib.parse import quote_plus
from langchain_community.utilities import SQLDatabase
from dotenv import load_dotenv

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
db_user = os.getenv("DB_USER", "root")
db_password = os.getenv("DB_PASSWORD", "root")
db_host = os.getenv("DB_HOST", "localhost")
db_port = os.getenv("DB_PORT", "3306")
db_name = os.getenv("DB_NAME", "mystore")

db_uri = f"mysql+pymysql://{quote_plus(db_user)}:{quote_plus(db_password)}@{db_host}:{db_port}/{db_name}"

st.markdown("""
<style>
.st-emotion-cache-wfksaw {
    justify-content: end;
        }
.st-emotion-cache-1anq8dj {
     padding: 0.5rem;
        }
[data-testid="stMarkdownContainer"] > div {
    background-color:rgb(14, 17, 23) !important;
}
</style>
""", unsafe_allow_html=True)



@st.cache_resource
def init_database():
    try:
        return SQLDatabase.from_uri(
            db_uri,
            engine_args={"connect_args": {"ssl": {"ca": certifi.where()}}}
        )
    except Exception as e:
        st.error(f"DB error: {e}")
        return None

@st.cache_resource
def init_llm(api_key: str):
    if not api_key:
        return None
    genai.configure(api_key=api_key)
    return genai.GenerativeModel("gemini-2.5-flash")

def initialize_connections():
    if not GOOGLE_API_KEY or GOOGLE_API_KEY == "YOUR_API_KEY_HERE":
        st.error("Please set your Google API Key in the code.")
        return None, None

    db = init_database()
    if db is None:
        st.error("Could not connect to database. Please check your database configuration.")
        return None, None

    llm = init_llm(GOOGLE_API_KEY)
    if llm is None:
        st.error("Could not initialize the AI model.")
        return None, None

    return db, llm

def clean_sql_query(query):
    cleaned_query = query.strip()

    prefixes_to_remove = [
        'SQLQuery:', 'SQL Query:', 'Query:', 'SQL:', 'sql:',
        'Here is the SQL query:', 'The SQL query is:', 'Answer:'
    ]
    for prefix in prefixes_to_remove:
        if cleaned_query.startswith(prefix):
            cleaned_query = cleaned_query[len(prefix):].strip()

    if cleaned_query.startswith('```sql'):
        cleaned_query = cleaned_query[6:]
    elif cleaned_query.startswith('```'):
        cleaned_query = cleaned_query[3:]
    if cleaned_query.endswith('```'):
        cleaned_query = cleaned_query[:-3]

    cleaned_query = cleaned_query.rstrip(';').strip()
    cleaned_query = re.sub(r'\s+', ' ', cleaned_query)
    return cleaned_query.strip()

def generate_sql_query(question, db, llm):
    try:
        table_info = db.get_table_info()
        prompt = f"""
You are a MySQL expert. Given an input question, create a syntactically correct MySQL query to run.

Database Schema:
{table_info}

IMPORTANT RULES:
- Return ONLY the SQL query, nothing else
- Do not include markdown formatting, backticks, or code blocks
- Do not include words like "SQLQuery:", "SQL:", "Query:"
- Return only the raw SQL command

Question: {question}
"""
        response = llm.generate_content(prompt)
        return response.text
    except Exception as e:
        raise Exception(f"Error generating SQL query: {str(e)}")

def generate_response(query, result, question, llm):
    try:
        prompt = f"""
You are a helpful data analyst. Based on the SQL query and its results, provide a clear conversational answer.

User's Question: {question}
SQL Query Executed: {query}
Query Results: {result}

Instructions:
- Provide a natural, conversational response
- Include specific numbers and details from the results
- Make it easy to understand for non-technical users
- If the result is empty, explain that clearly
- Use bullet points when helpful

Natural Language Response:
"""
        response = llm.generate_content(prompt)
        return response.text
    except Exception as e:
        raise Exception(f"Error generating response: {str(e)}")

def format_result_display(result):
    if not result:
        return "No data found for your query."
    try:
        lines = str(result).strip().split('\n')
        if len(lines) > 1:
            formatted = "**Results:**\n\n"
            for i, line in enumerate(lines[:10], 1):
                if line.strip():
                    formatted += f"{i}. {line}\n"
            if len(lines) > 10:
                formatted += f"\n... and {len(lines) - 10} more results"
            return formatted
        else:
            return f"**Result:** {result}"
    except:
        return f"**Result:** {result}"

def get_response(question, db, llm):
    try:
        with st.spinner("🤖 Generating SQL query..."):
            sql_query = generate_sql_query(question, db, llm)

        cleaned_sql_query = clean_sql_query(sql_query)

        with st.expander("🔍 Generated SQL Query", expanded=False):
            st.code(cleaned_sql_query, language="sql")

        with st.spinner("⚡ Executing query..."):
            result = db.run(cleaned_sql_query)

        with st.expander("📊 Raw Query Results", expanded=False):
            st.markdown(format_result_display(result))

        with st.spinner("💬 Generating natural language response..."):
            nlp_response = generate_response(cleaned_sql_query, result, question, llm)

        return nlp_response, result, cleaned_sql_query

    except Exception as e:
        st.error(str(e))
        return str(e), None, None

def main():
    st.title("🔍 SQL Query Assistant")
    st.markdown("Ask questions about your database in natural language!")

    db, llm = initialize_connections()
    if db is None or llm is None:
        st.stop()

    with st.sidebar:
        st.header("Database Info")
        st.write(f"**Host:** {db_host}:{db_port}")
        st.write(f"**Database:** {db_name}")
        st.write(f"**User:** {db_user}")

        if st.button("Test Connection"):
            try:
                tables = db.get_usable_table_names()
                st.success("✅ Database connected successfully!")
                st.write("**Available Tables:**")
                for table in tables:
                    st.write(f"- {table}")
            except Exception as e:
                st.error(f"❌ Connection failed: {str(e)}")

    with st.form("query_form"):
        col1, col2 = st.columns([5, 1], vertical_alignment="bottom")
    with col1:
        question = st.text_input(
            "Enter your question:",
            placeholder="e.g., How many t-shirts are in stock?"
        )
    with col2:
        ask_button = st.form_submit_button("Ask", type="primary", use_container_width=True)
    if ask_button:
        if question.strip():
            nlp_response, raw_result, sql_query = get_response(question, db, llm)

            if nlp_response and raw_result is not None:
                st.subheader("💬 AI Response:")
                st.markdown(f"""
                <div style="background-color: #f0f2f6; padding: 20px; border-radius: 10px; border-left: 5px solid #1f77b4;">
                {nlp_response}
                </div>
                """, unsafe_allow_html=True)

                st.markdown("---")
                st.write("**Query Information:**")
                st.write(f"✅ Query executed successfully on database: {db_name}")

                st.markdown("### 🔄 Follow-up Actions")
                col1, col2, col3 = st.columns(3)
                with col1:
                    if st.button("📊 More details", key="more_details"):
                        st.info(f"Try asking: 'Give more details about: {question}'")
                with col2:
                    if st.button("📈 Related stats", key="stats"):
                        st.info(f"Try asking: 'Related statistics for: {question}'")
                with col3:
                    if st.button("🔍 Similar queries", key="similar"):
                        st.info("Try: 'Show top 10...', 'What is the average...', 'Count of...'")
        else:
            st.warning("⚠️ Please enter a question.")

    with st.expander("💡 Example Questions", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("""
            **Basic Queries:**
            - Show me all t-shirts
            - How many t-shirts are in stock?
            - List all brands available
            - Show me all blue t-shirts

            **Statistical Queries:**
            - What is the average price of t-shirts?
            - Which brand has the most stock?
            - How many t-shirts have discounts?
            - What is the total inventory value?
            """)
        with col2:
            st.markdown("""
            **Advanced Queries:**
            - Show me the top 5 most expensive t-shirts
            - Which Nike shirts have discounts?
            - List t-shirts with stock less than 20
            - Show me all XL size t-shirts under $30

            **Business Intelligence:**
            - Which brand has the highest average price?
            - What is the total value of Adidas inventory?
            - Show discounts greater than 20%
            - Which color is most available?
            """)

    st.markdown("### 🚀 Quick Actions")
    quick_col1, quick_col2, quick_col3 = st.columns(3)
    with quick_col1:
        if st.button("📦 Show All T-Shirts", key="quick_products"):
            st.session_state['auto_question'] = "Show me all t-shirts with their prices"
    with quick_col2:
        if st.button("🏷️ Active Discounts", key="quick_discounts"):
            st.session_state['auto_question'] = "Show me all t-shirts that have discounts"
    with quick_col3:
        if st.button("📦 Low Stock Items", key="quick_stock"):
            st.session_state['auto_question'] = "Which t-shirts have stock quantity less than 20?"

    if 'auto_question' in st.session_state:
        auto_q = st.session_state['auto_question']
        del st.session_state['auto_question']
        st.success(f"**Auto Query:** {auto_q}")
        nlp_response, raw_result, sql_query = get_response(auto_q, db, llm)
        if nlp_response:
            st.markdown(f"""
            <div style="background-color: #f0f2f6; padding: 15px; border-radius: 8px;">
            {nlp_response}
            </div>
            """, unsafe_allow_html=True)

if __name__ == "__main__":
    main()