"""Allowlisted escalation functions for database-configured rules.

Each function takes three kinds of parameters:
- request: per-turn user data (conversation, user_meta)
- deps: services the function may call (topic_classifier)
- params: the rule's function_params from the database, validated by that function's model
"""
from dataclasses import dataclass
from functools import wraps
from typing import Optional
from pydantic import BaseModel, ConfigDict
from agent_core.services.skills.topic_classifier import TopicClassifier
from langchain_core.messages import HumanMessage


class EscalationRequest(BaseModel):
	"""Per-turn user data, the same for every function."""
	conversation: list
	user_meta: dict
	resolved_request: Optional[str] = None


@dataclass(frozen=True)
class EscalationDeps:
	"""Services the functions may call. A dataclass, not a model: services aren't data to validate."""
	topic_classifier: TopicClassifier

# function_name -> wrapped function. Filled by @escalation_function; only decorated functions are allowlisted.
ESCALATION_FUNCTIONS: dict = {}
def escalation_function(params_model: type[BaseModel]):
	"""Register the function under its name. The wrapper builds request and deps from the
	non-configurable inputs, validates function_params, then calls the function."""
	def decorator(function):
		@wraps(function)
		async def run(function_params: Optional[dict], *, conversation: list, user_meta: Optional[dict], topic_classifier: TopicClassifier, resolved_request: Optional[str] = None) -> Optional[str]:
			return await function(
				EscalationRequest(
					conversation=conversation,
					user_meta=user_meta or {},
					resolved_request=resolved_request,
				),
				EscalationDeps(topic_classifier=topic_classifier),
				params_model.model_validate(function_params or {}),
			)
		ESCALATION_FUNCTIONS[function.__name__] = run
		return run
	return decorator

### ------- Escalation functions ------- ###

### --- topic_redirect escalation function ---

class TopicRedirectParams(BaseModel):
	"""function_params for topic_redirect. Unknown keys are rejected."""
	model_config = ConfigDict(extra="forbid")
	topics: list[str]
	countries: list[str]
	message: str
	exclude_topics: list[str] = []



@escalation_function(TopicRedirectParams)
async def topic_redirect(request: EscalationRequest, deps: EscalationDeps, params: TopicRedirectParams) -> Optional[str]:
	"""Return the redirect message when country and semantic intent both match.

	Country names/codes must use the same representation as user_meta.country.
	"""

	# Keeps the matcher prompt short for Haiku on long threads; older turns rarely change the current intent.
	MAX_USER_MESSAGES = 10

	country = request.user_meta.get("country")

	if not isinstance(country, str) or not country.strip() or country.strip().casefold() not in {
		value.strip().casefold() for value in params.countries
	}:
		return None
	conversation = request.conversation
	user_messages = [str(message.text).strip() for message in conversation if isinstance(message, HumanMessage)]
	user_messages = [text for text in user_messages if text][-MAX_USER_MESSAGES:]
	resolved_request = (request.resolved_request or "").strip()
	if resolved_request and resolved_request not in user_messages:
		user_messages.append(resolved_request)
	topics = params.topics + params.exclude_topics
	result = await deps.topic_classifier.match_topics(user_messages, topics, user_meta=request.user_meta)
	matched = {topics[number - 1] for number in result.matched}
	return params.message if matched.intersection(params.topics) and not matched.intersection(params.exclude_topics) else None
