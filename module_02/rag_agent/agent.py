import os
from dotenv import load_dotenv

# Load .env.local from project root (2 dirs up from this file)
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, "../../"))
env_path = os.path.join(project_root, ".env.local")
load_dotenv(env_path)

if "GOOGLE_API_KEY" not in os.environ:
    print(f"⚠️ Warning: GOOGLE_API_KEY not found in {env_path}")

from google.adk.agents import Agent
from google.adk.tools import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams, StdioServerParameters

# Calculate absolute path to the database to ensure it works from any CWD
collection_name = os.environ.get("CHROMA_COLLECTION", "demo_docs")
default_db = "lab_rag_db" if collection_name != "demo_docs" else "demo_rag_db"
db_dir = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    os.environ.get("CHROMA_DB_DIR", default_db),
)

import shutil

# Define the Chroma Tool connection
# This spins up a local MCP server that talks to the selected Chroma folder
chroma_cmd = shutil.which("chroma-mcp")
if chroma_cmd:
    mcp_cmd = chroma_cmd
    mcp_args = ["--client-type", "persistent", "--data-dir", db_dir]
else:
    mcp_cmd = "uvx"
    mcp_args = ["--with", "pydantic<2.14", "chroma-mcp", "--client-type", "persistent", "--data-dir", db_dir]

chroma_tool = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=mcp_cmd, 
            args=mcp_args,
        ),
        timeout=30.0
    )
)

 # Create the Agent
root_agent = Agent(
    model='gemini-3.5-flash-lite',
    name='rag_agent',
    instruction=f"""You are a RAG Analyst. 
    Use the `chroma_query_documents` (or similar) tool to answer questions based on the user's document collection.
    The collection name is '{collection_name}'.
    If you find relevant info, summarize it concisely and cite source/line metadata when available.
    """,
    tools=[chroma_tool]
)
