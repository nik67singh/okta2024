import boto3
from boto3.dynamodb.conditions import Key
import random, string
import os


class DbRecords:
    def get_table(self, table_name):
        return self.dynamodb.Table(table_name)

    def get_query(self,source):
        table = self.get_table(os.environ['dynamoDb_name'])
        response = table.query(
            KeyConditionExpression=Key('source').eq(source)
        )
        return response

    def __init__(self, boto_client: object, source: str):
        if not boto_client:
            self.dynamodb = boto3.resource('dynamodb')
        else:
            self.dynamodb = boto_client.resource('dynamodb')
        self.response = self.get_query(source)

    def store_feedback_id(self, query_id: str, result_id: str) -> str:
        feedback_id = ''.join(random.choices(string.ascii_letters + string.digits, k=21))
        table = self.get_table(os.environ['dynamoDb_feedback_name'])
        table.put_item(
            Item={
                "id":  feedback_id,
                "query_id": query_id,
                "result_id": result_id
            })
        return feedback_id

    def get_feedback_id(self, feedback_id: str) -> dict:
        table = self.get_table(os.environ['dynamoDb_feedback_name'])
        response = table.query(
            KeyConditionExpression=Key('id').eq(feedback_id)
        )
        return response

    def get_llm_config(self):
        return self.response.get('Items', [{}])[0].get('llm_config', {})

    def get_prompt(self):
        return self.response.get('Items', [{}])[0].get('prompt_details', {}).get('prompt', None)

    def get_index_id(self):
        return self.response.get('Items', [{}])[0].get('kendra_index_id', None)

    def get_attribute_filter(self):
        return self.response.get('Items', [{}])[0].get('kendra_attribute_filter', None)

    def get_combine_docs_chain_template(self):
        return self.response.get('Items', [{}])[0].get('combine_docs_chain_template', {}).get('prompt', None)

    def get_combine_docs_llm_config(self):
        return self.response.get('Items', [{}])[0].get('combine_docs_chain_template', {}).get('llm_config', None)

    def get_condensed_question_prompt_template(self):
        return self.response.get('Items', [{}])[0].get('condensed_Question_prompt', {}).get('prompt', None)

    def get_condensed_question_config(self):
        return self.response.get('Items', [{}])[0].get('condensed_Question_prompt', {}).get('llm_config', None)