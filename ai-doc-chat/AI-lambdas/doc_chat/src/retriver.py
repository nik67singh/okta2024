from typing import List, Optional, Dict
import boto3

query_id = ''


class Retriever:  # Removed BaseRetriever inheritance
    """
    Directly using Boto3 for Kendra retrieval.
    """

    def __init__(
        self,
        index_id: str,
        region_name: str,
        top_k: int = 5,
        attribute_filter: Optional[Dict] = None,
        min_score_confidence: float = 0.0,  # Not used directly, adapt as needed
        groups: Optional[List[str]] = None,
        user_id: Optional[str] = None
    ):
        self.index_id = index_id
        self.region_name = region_name
        self.top_k = top_k
        self.attribute_filter = attribute_filter
        self.groups = groups
        self.user_id = user_id

    def _kendra_query(self, boto3_client: object, query: str) -> List[dict]:  # Return List[dict]
        global query_id
        client = boto3.client('kendra', region_name=self.region_name)
        if boto3_client:
            client = boto3_client.client('kendra', region_name=self.region_name)
        
        kendra_kwargs = {
            "IndexId": self.index_id,
            "QueryText": query.strip()[0:999],
            "PageSize": self.top_k
        }

        UserContext = {}

        if self.user_id is not None:
            UserContext["UserId"] = self.user_id

        if self.groups is not None and len(self.groups) > 0:
            UserContext["Groups"] = self.groups

        if UserContext:
            kendra_kwargs["UserContext"] = UserContext

        if self.attribute_filter is not None:
            kendra_kwargs["AttributeFilter"] = self.attribute_filter

        response = client.retrieve(**kendra_kwargs)
        query_id = response["QueryId"]
        return response["ResultItems"]

    @staticmethod
    def get_query_id() -> str:
        global query_id
        return query_id