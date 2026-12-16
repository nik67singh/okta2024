"""Process and format retrieval results."""
import logging
from typing import Dict, List, Any
from ..utils.document_utils import DocumentLinkConverter

logger = logging.getLogger(__name__)


class RetrievalResultProcessor:
    """Process Kendra and Web Search results."""
    
    async def process_results(
        self, 
        kendra_results: List[Dict],
        web_results: List[Dict]
    ) -> Dict[str, Any]:
        """Process results and extract sources."""
        sources = await self._extract_sources(kendra_results, web_results)
        confidence = self._calculate_confidence(kendra_results)
        
        return {
            "kendra_results": kendra_results,
            "web_results": web_results,
            "sources": sources,
            "kendra_confidence": confidence
        }
    
    async def _extract_sources(
        self, 
        kendra_results: List[Dict],
        web_results: List[Dict]
    ) -> List[Dict]:
        """Extract source documents for UI."""
        sources = []
        
        # Add high-confidence Kendra sources
        for doc in kendra_results:
            if doc.get("confidence") in ["HIGH", "VERY_HIGH"]:
                link = await DocumentLinkConverter.convert_uri_to_link(
                    doc.get("uri", ""), 
                    doc.get("title", "")
                )
                sources.append({
                    "link": link,
                    "title": doc.get("title", ""),
                    "confidence": doc.get("confidence", "MEDIUM"),
                    "source": "kendra"
                })
        
        # Add web sources (remaining slots)
        remaining = 9 - len(sources)
        for doc in web_results[:remaining]:
            sources.append({
                "link": doc.get("url", ""),
                "title": doc.get("title", ""),
                "confidence": "MEDIUM",
                "source": "web"
            })
        
        return sources
    
    def _calculate_confidence(self, kendra_results: List[Dict]) -> float:
        """Calculate average confidence score."""
        if not kendra_results:
            return None
        
        confidence_map = {
            "VERY_HIGH": 0.95,
            "HIGH": 0.85,
            "MEDIUM": 0.65,
            "LOW": 0.45
        }
        
        scores = [
            confidence_map.get(doc.get("confidence", "MEDIUM"), 0.65)
            for doc in kendra_results
        ]
        
        return sum(scores) / len(scores) if scores else None