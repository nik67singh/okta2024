import os
import json
import sys
import traceback
from langchain_core.prompts import PromptTemplate
from llm import ManageLLM
from db.dynamodb import DbRecords
region = os.environ['AWS_REGION']


def chunk_list(lst, chunk_size:int):
    return [lst[i:i + chunk_size] for i in range(0, len(lst), chunk_size)]


def lambda_handler(event, _) -> dict:
    try:
        body = json.loads(event["body"])
        payload = body["payload"]
        db_records = DbRecords(source=payload["source"])

        template = db_records.get_prompt()
        context = payload.get("input", "")

        prompt = PromptTemplate.from_template(template)
        llm, _ = ManageLLM().get_llm(db_records.get_llm_config())

        if "chat_history" in payload:
            chat_chunk = ""
            context = ""
            context_chunk = ""
            if len(payload["chat_history"]) <= 4:
                for summary_count, his in enumerate(payload["chat_history"]):
                    context_chunk += "summary " + str(summary_count) + his[0] + " " + his[1]

            else:
                history = chunk_list(payload["chat_history"], 3)
                summary_prompt = PromptTemplate.from_template("summarize the following chat history keeping all the context this needs to be passed back to generate support mail : {summary}")
                summary_chain = summary_prompt | llm
                for summary_count, his in enumerate(history):
                    for k in his:
                        chat_chunk += k[0] + " " + k[1]
                    generated_question = summary_chain.invoke({"summary": chat_chunk}).content
                    context_chunk += "summary " + str(summary_count) + generated_question

            context = {"summary": context_chunk}

        llm_chain = prompt | llm
        generated_question = llm_chain.invoke(context).content
        return {
            'statusCode': 200,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({"reply": generated_question})
        }

    except Exception as exc:
        exc_info = sys.exc_info()
        print(''.join(traceback.format_exception(*exc_info)))
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': ''.join(traceback.format_exception(*exc_info))
        }
