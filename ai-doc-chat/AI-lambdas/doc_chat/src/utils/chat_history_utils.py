class ChatHistoryUtils:
    """
    Utility class for handling chat history operations.
    """
    
    @staticmethod
    def load_chat_history(payload: dict) -> list:
        """
        Extracts chat history from the request payload.
        
        Args:
            payload: Request payload containing chat history
            
        Returns:
            list: Formatted chat history
        """
        chat_history = []
        if 'chat_history' in payload and payload.get('chat_history') is not None:
            for pair in payload['chat_history']:
                chat_history.append((pair[0], pair[1]))
        return chat_history