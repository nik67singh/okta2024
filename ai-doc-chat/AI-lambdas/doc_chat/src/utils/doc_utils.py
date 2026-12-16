import os
import logging
from typing import Dict, List, Any
import boto3
from boto3.dynamodb.conditions import Attr
import urllib.parse

logger = logging.getLogger("DocumentUtils")


class DocumentUtils:
    """
    Utility class for document formatting operations related to retrieval and reranking.
    """

    @staticmethod
    def prepare_documents_for_reranking(documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Prepares document structures for reranking.

        Args:
            documents: Raw document results

        Returns:
            List[Dict[str, Any]]: Documents formatted for reranking
        """
        return [{
            'inlineDocumentSource': {
                'jsonDocument': {
                    'id': doc.get('Id', ''),
                    'text': doc['Content'],
                    'title': doc['DocumentTitle'],
                    'uri': doc['DocumentURI'],
                    'confidence': doc['ScoreAttributes']['ScoreConfidence']
                },
                'type': 'JSON'
            },
            'type': 'INLINE'
        } for doc in documents]

    @staticmethod
    def create_reranking_request(
            formatted_documents: List[Dict[str, Any]],
            human_input: str,
            num_results: int = 5
    ) -> Dict[str, Any]:
        """
        Creates the reranking request structure.

        Args:
            formatted_documents: Documents formatted for reranking
            human_input: User query

        Returns:
            Dict[str, Any]: Reranking request structure
        """
        return {
            'queries': [{
                'textQuery': {
                    'text': human_input
                },
                'type': 'TEXT'
            }],
            'rerankingConfiguration': {
                'bedrockRerankingConfiguration': {
                    'modelConfiguration': {
                        'modelArn': os.getenv("BEDROCK_RERANKING_MODEL_ARN",
                                              "arn:aws:bedrock:us-west-2::foundation-model/cohere.rerank-v3-5:0"),
                    },
                    'numberOfResults': num_results
                },
                'type': 'BEDROCK_RERANKING_MODEL'
            },
            'sources': formatted_documents
        }

    @staticmethod
    def process_reranked_documents(
            reranked_docs: List[Dict[str, Any]],
            formatted_documents: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Processes reranked documents to create final content list.

        Args:
            reranked_docs: Results from reranking
            formatted_documents: Original formatted documents

        Returns:
            List[Dict[str, Any]]: Final formatted content for answer generation
        """
        # Sort by relevance score
        sorted_docs = sorted(reranked_docs, key=lambda x: x['relevanceScore'], reverse=True)

        # Get indices of top documents
        matching_indices = [doc['index'] for doc in sorted_docs]
        matching_documents = [formatted_documents[i] for i in matching_indices]

        # Create final content list
        final_contents = []
        for i, doc in enumerate(matching_documents):
            doc_content = doc['inlineDocumentSource']['jsonDocument']
            final_contents.append(doc_content)
            logger.info(f"Document {i + 1}:")
            logger.info(f"Title: {doc_content['title']}")
            logger.info(f"URI: {doc_content['uri']}")
            logger.debug("-" * 80)  # Detailed separator only in debug mode

        return final_contents

    @staticmethod
    def format_fallback_documents(documents: List[Dict[str, Any]], limit: int = 5) -> List[Dict[str, Any]]:
        """
        Creates a fallback document list when reranking fails.

        Args:
            documents: Original document results
            limit: Maximum number of documents to include

        Returns:
            List[Dict[str, Any]]: Formatted document list
        """
        final_contents = []
        for i, doc in enumerate(documents[:limit], 1):
            final_content = {
                'id': doc.get('Id', ''),
                'confidence': doc['ScoreAttributes']['ScoreConfidence'],
                'text': doc['Content'],
                'title': doc['DocumentTitle'],
                'uri': doc['DocumentURI']
            }
            final_contents.append(final_content)
            logger.info(f"{i}. Title: {doc['DocumentTitle']}")

        return final_contents

    @staticmethod
    def get_confidence_score(result: List[Dict[str, Any]]) -> float:
        """
        Calculates the average confidence score from document results.

        Args:
            result: List of document results

        Returns:
            float: Average confidence score (0.0 to 1.0)
        """
        confidence_map = {
            "NOT_AVAILABLE": 0.0,
            "LOW": 0.25,
            "MEDIUM": 0.50,
            "HIGH": 0.75,
            "VERY_HIGH": 1.0,
        }
        mapped_scores = []
        if len(result) > 0:
            for doc in result:
                scoreConfidence = doc['confidence']
                score = confidence_map.get(scoreConfidence, confidence_map["NOT_AVAILABLE"])
                mapped_scores.append(score)
        average_confidence = round(sum(mapped_scores) / len(mapped_scores) if mapped_scores else 0.0, 2)
        return average_confidence

    @staticmethod
    def get_result_id(result: List[Dict[str, Any]]) -> str:
        """
        Gets the ID of the first document in results.

        Args:
            result: List of document results

        Returns:
            str: Document ID or empty string
        """
        if len(result) == 0:
            return ''
        return result[0]['id']

    @staticmethod
    def get_drive_link(link: str) -> str:
        """
        Converts s3 link to a public URL.

        Args:
            link: S3 link is URL encoded decode it stip file name find the file id from dynamoDB

        Returns:
            str: Public URL for the document
        """
        # Url decode the link
        link = urllib.parse.unquote(link)
        logger.debug(f"Decoded link: {link}")
        # Extract file from the link
        file_name = link.split("/")[-1]
        if file_name.split(".")[-1] == "xml":
            file_name = link.split("/")[-2]
        #  fetch file id from based on file name
        table = boto3.resource('dynamodb').Table(os.environ["Google_drive_dynamodb"])
        # query the table at attribute file_name and contains file_name
        response = table.scan(
            FilterExpression=Attr('file_name').contains(file_name)
        )
        items = response.get('Items', [])
        if items and len(items) > 0 and 'file_id' in items[0]:
            return items[0]['link']
        else:
            logger.warning(f"No matching file found in DynamoDB or file_id missing. File name might not exist.")
            return "https://drive.google.com/"  # Default fallback URL

    def update_document_links(self, documents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Update S3 links to Google Drive links in document URIs in-place.
        
        Args:
            documents: List of document results with potential S3 links
            
        Returns:
            List[Dict[str, Any]]: Documents with updated URIs (same objects, modified in-place)
        """
        for doc in documents:
            if 'uri' in doc and os.environ.get('S3_bucket_url', '') in doc['uri']:
                doc['uri'] = self.get_drive_link(doc['uri'])
        return documents

    def get_docs(self, result: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        """
        Converts document results to a format suitable for API response.

        Args:
            result: List of document results

        Returns:
            List[Dict[str, str]]: Formatted document list with links and titles
        """
        docs = []

        if len(result) > 0:
            for doc in result:
                if doc['uri'].startswith('500'):
                    docs.append({"link": "https://okta.lightning.force.com/lightning/r/Case/" + doc['uri'] + "/view",
                                 "title": "Case: " + doc['uri'].strip()})
                # elif os.environ['S3_bucket_url'] in doc['uri']:
                #     docs.append({"link": self.get_drive_link(doc['uri']), "title": doc['title'].strip().split(".")[0]})
                else:
                    docs.append({"link": doc['uri'], "title": doc['title'].strip()})
        return docs