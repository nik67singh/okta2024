# Database Runbook: Populating DB with Embedded Utterances

## Overview

This runbook describes the process of preparing utterance data, generating embeddings using a language model, and populating the database with embedded utterances for semantic search capabilities.

## Prerequisites

- Application deployed. 
- Application S3 bucket created.
- Application can connect to the database.

## Steps

### 1. Upload Sentence Transformers Model Weights
Upload zipped sentence transformers model weights cache to the application S3 bucket. The S3 key should be in the format `models/<model_name>.zip`.
Here is an example of S3 path for the zipped model weights cache:
```
s3://ai-agents-external-dev-us-west-2-334602727034/models/all-MiniLM-L6-v2.zip
```

### 2. Bounce Backend Pods
Specify `EMBEDDING_MODEL` environment variable for backend pods by providing the uploaded zip name and bounce the pods to apply the changes.
Please note if model weights was not in S3 bucket before (the very 1st deployment) the backend will fail to start, 
and you will need to bounce the service after uploading the model weights to S3 even if you have already set the `EMBEDDING_MODEL` environment variable.
Following the example from the previous step this is how the environment variable should be initialized `EMBEDDING_MODEL=all-MiniLM-L6-v2`,
and you should not include the `.zip` file extension in the environment variable value.

### 3. Synthesize Utterances [skippable]
Note: if you already have utterances in the application S3 bucket you can skip this and go the ingestion step.
SSH to any backend pod, change directory to `/support` and run this command to synthesize utterances and place them
to the application S3 bucket, replace `<port>` with the agent API server port running on the pod:
```shell
PYTHONPATH=.:/api python3 -m okta.tdi.external.support.utterances synth http://localhost:<port>
```

### 3. Ingest Utterances
After utterances are synthesized and placed in the application S3 bucket, 
stay in the same `/support` directory (see previous step) and run the following command to kick-off ingestion.
Please note in this case you also need to provide the `<skill id>` as an argument, 
which is the primary key of the skill for which you want to ingest utterances.
Go to the `cs_external.skill` table in the database, and look up `Agent Chat` skill row, then use its primary key for the skill id argument.
```shell
PYTHONPATH=.:/api python3 -m okta.tdi.external.support.utterances ingest http://localhost:<port> <skill id>
```

### 4. Verify Utterances
After the ingestion process is completed, you can verify that the utterances are embedded and populated in the database 
by checking tables `cs_external.skill_category` and `cs_external.skill_utterance`.
The backend pods can serve requests after this, and you don't have to bounce them.