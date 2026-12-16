"""Script to list all available agents in the database."""
import sys
import os

# Add agent_core to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from agent_core.core import DatabaseManager


def list_agents():
    """List all available agents from the database."""
    # Initialize database manager (it creates its own SecretsManager)
    db_manager = DatabaseManager()
    
    # Query to get all agents
    query = """
        SELECT DISTINCT agent_id, agent_name
        FROM agent_config_view
        ORDER BY agent_name
    """
    
    try:
        with db_manager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query)
                agents = cursor.fetchall()
                
                if agents:
                    print("\n=== Available Agents ===\n")
                    for agent_id, agent_name in agents:
                        print(f"Agent ID: {agent_id}")
                        print(f"Agent Name: {agent_name}")
                        print("-" * 80)
                else:
                    print("\nNo agents found in the database.")
                    
    except Exception as e:
        print(f"Error querying database: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    list_agents()
