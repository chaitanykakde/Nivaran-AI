import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['MCP_CONFIRMATION_SECRET']='offline-test-confirmation-secret-32-characters'
os.environ['MCP_SERVICE_TOKEN']='offline-test-service-token'
os.environ['MCP_BACKEND_URL']='http://backend.test'
