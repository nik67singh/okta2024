import os
from langchain_openai import ChatOpenAI
from langchain_aws import ChatBedrock
from secret import AwsSecret

region = os.environ['AWS_REGION']
SECRET_STRING = 'SecretString'


class ManageLLM:
    def get_open_ai_llm(self, model_id: str, llm_config: dict):
        api_key = AwsSecret.get_secret(os.environ['SECRET_NAME'])
        os.environ["OPENAI_API_KEY"] = api_key[SECRET_STRING]
        temperature = llm_config.pop("temperature", None)
        presence_penalty = llm_config.pop("presence_penalty", None)
        frequency_penalty = llm_config.pop("frequency_penalty", None)
        max_tokens = llm_config.pop("max_tokens", None)

        llm = ChatOpenAI(
            model=model_id,
            temperature=temperature,
            frequency_penalty=presence_penalty,
            presence_penalty=frequency_penalty,
            max_tokens=max_tokens,
            model_kwargs=llm_config
        )
        condense_question_llm = ChatOpenAI(
            model=model_id,
            temperature=temperature,
            frequency_penalty=presence_penalty,
            presence_penalty=frequency_penalty,
            max_tokens = max_tokens,
            model_kwargs=llm_config
        )
        return llm, condense_question_llm

    def get_bedrock_llm(self, model_id: str, llm_config: dict):
        endpoint_url = llm_config.pop("endpoint_url", "")
        llm_config["max_tokens"] = int(llm_config["max_tokens"])
        llm_config["temperature"] = float(llm_config["temperature"])
        llm = ChatBedrock(
            model_id=model_id,
            endpoint_url=endpoint_url,
            model_kwargs=llm_config
        )
        condense_question_llm = ChatBedrock(
            model_id=model_id,
            endpoint_url=endpoint_url,
            model_kwargs=llm_config
        )
        return llm, condense_question_llm

    def get_llm(self, llm_config: dict):
        model = llm_config.get('model', "")
        llm_config.pop('model', None)
        if model is not None and 'gpt' in model:
            return self.get_open_ai_llm(model, llm_config)
        else:
            return self.get_bedrock_llm(model, llm_config)