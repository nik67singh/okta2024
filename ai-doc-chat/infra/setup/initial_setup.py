import boto3
from boto3.dynamodb.conditions import Key
import os

region = os.environ['aws_region']
dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(os.environ['dynamoDb_name'])

response = table.query(
    KeyConditionExpression=Key('source').eq('ask-bt')
)

table.put_item(
    Item={
        "source": "ask-bt",
        "condensed_Question_prompt": "Given a chat history and the latest user question which might reference context in the chat history, formulate a standalone question which can be understood. Without the chat history, Do NOT answer the question, just reformulate it if needed and otherwise return it as is.",
        "combine_docs_chain_template": "You are an IT Engineer support assistant for answering questions in your own words from the context given to you. Keep the answer concise within 5 sentences. Provide a conversational answer. \n If the answer does not exist in the context provided, say you dont know. Don't try to make up an answer. \n \n Context: {context} \n \n Assistant:",
        "kendra_index_id": "<ask_bt_Kendra_id>",
        "attribute_filter": {
            "OrAllFilters": [
                {
                    "EqualsTo": {
                        "Key": "_data_source_id",
                        "Value": {
                            "StringValue": "<ask-bt-pgvector-ID>"
                        }
                    }
                }
            ]
        }
    }
)


table.put_item(
    Item={
    "combine_docs_chain_template": "You are a customer support agent assistant for answering questions in your own words from the context given to you. Keep the answer concise. Provide a conversational answer. \n If the answer does not exist in the context, say you dont know.  Don't try to make up an answer.  \n \n  Context: {context} \n \n Assistant :",
    "source": "csm",
    "condensed_Question_prompt": "Given a chat history and the latest user question which might reference context in the chat history, formulate a standalone question which can be understood. Without the chat history, Do NOT answer the question, just reformulate it if needed and otherwise return it as is.",
    "kendra_index_id" : "<csm_kendra_id>",
    "attribute_filter" : {
        "OrAllFilters": [
            {
                "EqualsTo": {
                    "Key": "_data_source_id",
                    "Value": {
                        "StringValue": "<conflunce-source-id>"
                    }
                }
            },
            {
                "EqualsTo": {
                    "Key": "_data_source_id",
                    "Value": {
                        "StringValue": "<csm-s3-source-id>"
                    }
                }
            },
            {
                "EqualsTo": {
                    "Key": "_data_source_id",
                    "Value": {
                        "StringValue": "<webcrawler-csm-source-id>"
                    }
                }
            }
        ]
    }
    }
)
