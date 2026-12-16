import os
import boto3
from botocore.exceptions import ClientError
import base64
import json
import requests

region = os.environ['AWS_REGION']
SECRET_STRING = 'SecretString'


class AwsSecret:
    @staticmethod
    def get_secret(secret_name: str) -> dict:
        headers = {"X-Aws-Parameters-Secrets-Token": os.environ['AWS_SESSION_TOKEN']}
        url = f"http://localhost:2773/secretsmanager/get?secretId={secret_name}"
        response = requests.get(
            headers=headers,
            url=url
        ).text

        if SECRET_STRING in response:
            secret = json.loads(json.loads(response)[SECRET_STRING])
            return secret
        else:
            decoded_binary_secret = json.loads(base64.b64decode(json.loads(requests)[SECRET_STRING]))
            return decoded_binary_secret