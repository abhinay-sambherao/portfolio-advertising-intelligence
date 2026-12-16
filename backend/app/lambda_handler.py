# Optional: for AWS Lambda deployment (API Gateway HTTP API)
# pip install mangum
from mangum import Mangum
from .main import app

handler = Mangum(app)
