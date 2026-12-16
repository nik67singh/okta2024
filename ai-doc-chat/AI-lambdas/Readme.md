# Usage Payload As per Use case

## Doc_Chat
Doc chat Central API create to support use cases related to chat.

### Standard Payload BODY
- question: User asked question
- source : location from where Request is raised contact dev for available source ID
- chat_history : OPTIONAL - you can pass Chat History in case if you require bot to know previous context

```JSON
{
  "payload": {
    "question": "Where is its headquarter?",
     "source" : "<source>",
     "chat_history": [["who is the ceo of okta", "..."]],
     "user" : "abc@okta.com",
     "group" : ["okta.com"]

  }
}
```
The `user` or `group` fields are optional but must be provided when accessing restricted content for specific users. They are optional parameters.

Okta.com acts a group if we need to access files or data that's restricted as internal to "OKTA ONLY" and not user specific.

**Important:** All documents under ACL are restricted to specific users and groups and will not be accessed without proper permissions.

## Feedback API
Central API that supports to record feedback from doc chat API. Which is in-turn used to improve the search results as result improving overall response quality. 

### Standard Payload BODY
- Feedback ID : returned by Doc chat
- Source : location from where Request is raised contact dev for available source ID
- Vote : Boolean value true stands for upvote

```JSON
{
        "payload": {
            "feedback_id": "<feedback-ID>",
            "source": "<source>",
            "vote": true
        }
}
```

## Prompt LLM
Central API for all the Single prompt API.

### topic-extraction

```json
{
  "payload": {
    "input": {"question" : "<query to be extracted>"},
     "source" : "<source>"
  }
}
```

### Email-Naboo

```json
{
    "payload": {
        "source": "email-naboo",
        "chat_history": [
            [
                "...",
                "..."
            ],
            [
                "...",
                "..."
            ]
        ]
    }
}
```
