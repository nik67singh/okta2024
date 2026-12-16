#!/usr/bin/env python3
"""
FGA Permission Management Tool
Usage: python scripts/fga_manager.py [command] [args]
"""

import asyncio
import json
import sys
import os
from typing import List, Set, Dict, Any

# Add current directory to path (since we're in apps/api/)
sys.path.insert(0, os.path.dirname(__file__))

try:
    from middleware.fga_auth import (
        get_fga_config,
        get_fga_access_token,
        query_fga_user_permissions
    )
    import httpx
except ImportError as e:
    print(f"❌ Error importing required modules: {e}")
    print("Make sure you're running this from the project root directory")
    sys.exit(1)


class FGAManager:
    """Manage OpenFGA permissions for agents"""
    
    def __init__(self):
        self.config = None
        self.access_token = None
    
    async def initialize(self):
        """Initialize FGA configuration and access token"""
        try:
            self.config = get_fga_config()
            self.access_token = await get_fga_access_token()
            print("✅ FGA Manager initialized")
            print(f"   API URL: {self.config['api_url']}")
            print(f"   Store ID: {self.config['store_id']}")
            return True
        except Exception as e:
            print(f"❌ Failed to initialize FGA Manager: {e}")
            return False
    
    async def add_permission(self, user_email: str, agent_id: str) -> bool:
        """Add permission for user to access agent"""
        try:
            url = f"{self.config['api_url']}/stores/{self.config['store_id']}/write"
            
            payload = {
                "writes": {
                    "tuple_keys": [
                        {
                            "user": f"user:{user_email}",
                            "relation": "can_access",
                            "object": f"slack_app:{agent_id}"
                        }
                    ]
                }
            }
            
            # For local development, allow disabling SSL verification if needed
            verify_ssl = os.environ.get("FGA_VERIFY_SSL", "true").lower() != "false"
            
            async with httpx.AsyncClient(verify=verify_ssl) as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json"
                    }
                )
                
                if response.status_code in [200, 201]:
                    print(f"✅ Added permission: {user_email} → slack_app:{agent_id}")
                    return True
                else:
                    print(f"❌ Failed to add permission: {response.status_code}")
                    print(f"   Response: {response.text}")
                    return False
                    
        except Exception as e:
            print(f"❌ Error adding permission: {e}")
            return False
    
    async def remove_permission(self, user_email: str, agent_id: str) -> bool:
        """Remove permission for user to access agent"""
        try:
            url = f"{self.config['api_url']}/stores/{self.config['store_id']}/write"
            
            payload = {
                "deletes": {
                    "tuple_keys": [
                        {
                            "user": f"user:{user_email}",
                            "relation": "can_access",
                            "object": f"slack_app:{agent_id}"
                        }
                    ]
                }
            }
            
            # For local development, allow disabling SSL verification if needed
            verify_ssl = os.environ.get("FGA_VERIFY_SSL", "true").lower() != "false"
            
            async with httpx.AsyncClient(verify=verify_ssl) as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json"
                    }
                )
                
                if response.status_code in [200, 201]:
                    print(f"✅ Removed permission: {user_email} → slack_app:{agent_id}")
                    return True
                else:
                    print(f"❌ Failed to remove permission: {response.status_code}")
                    print(f"   Response: {response.text}")
                    return False
                    
        except Exception as e:
            print(f"❌ Error removing permission: {e}")
            return False
    
    async def list_user_permissions(self, user_email: str) -> Set[str]:
        """List all agents a user can access"""
        try:
            agent_ids = await query_fga_user_permissions(user_email)
            
            if agent_ids:
                print(f"✅ User {user_email} has access to {len(agent_ids)} agents:")
                for agent_id in agent_ids:
                    print(f"   • {agent_id}")
            else:
                print(f"ℹ️  User {user_email} has no FGA permissions")
            
            return agent_ids
            
        except Exception as e:
            print(f"❌ Error listing user permissions: {e}")
            return set()
    
    async def list_agent_users(self, agent_id: str) -> List[str]:
        """List all users who can access an agent"""
        try:
            url = f"{self.config['api_url']}/stores/{self.config['store_id']}/read"
            
            payload = {
                "tuple_key": {
                    "object": f"slack_app:{agent_id}",
                    "relation": "can_access"
                }
            }
            
            # For local development, allow disabling SSL verification if needed
            verify_ssl = os.environ.get("FGA_VERIFY_SSL", "true").lower() != "false"
            
            async with httpx.AsyncClient(verify=verify_ssl) as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json"
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    tuples = data.get("tuples", [])
                    users = [t["key"]["user"].replace("user:", "") for t in tuples]
                    
                    if users:
                        print(f"✅ Agent {agent_id} is accessible to {len(users)} users:")
                        for user in users:
                            print(f"   • {user}")
                    else:
                        print(f"ℹ️  Agent {agent_id} has no user permissions")
                    
                    return users
                else:
                    print(f"❌ Failed to list agent users: {response.status_code}")
                    print(f"   Response: {response.text}")
                    return []
                    
        except Exception as e:
            print(f"❌ Error listing agent users: {e}")
            return []
    
    async def bulk_add_permissions(self, permissions_file: str) -> bool:
        """Add multiple permissions from JSON file"""
        try:
            with open(permissions_file, 'r') as f:
                data = json.load(f)
            
            url = f"{self.config['api_url']}/stores/{self.config['store_id']}/write"
            
            # For local development, allow disabling SSL verification if needed
            verify_ssl = os.environ.get("FGA_VERIFY_SSL", "true").lower() != "false"
            
            async with httpx.AsyncClient(verify=verify_ssl) as client:
                response = await client.post(
                    url,
                    json=data,
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json"
                    }
                )
                
                if response.status_code in [200, 201]:
                    tuple_count = len(data.get("writes", {}).get("tuple_keys", []))
                    print(f"✅ Successfully added {tuple_count} permissions from {permissions_file}")
                    return True
                else:
                    print(f"❌ Failed to add permissions: {response.status_code}")
                    print(f"   Response: {response.text}")
                    return False
                    
        except FileNotFoundError:
            print(f"❌ File not found: {permissions_file}")
            return False
        except json.JSONDecodeError:
            print(f"❌ Invalid JSON in file: {permissions_file}")
            return False
        except Exception as e:
            print(f"❌ Error bulk adding permissions: {e}")
            return False


def print_usage():
    """Print usage information"""
    print("""
FGA Permission Management Tool

Usage:
  python scripts/fga_manager.py <command> [arguments]

Commands:
  add <user_email> <agent_id>           Add permission for user to access agent
  remove <user_email> <agent_id>        Remove permission for user to access agent
  list-user <user_email>                List all agents a user can access
  list-agent <agent_id>                 List all users who can access an agent
  bulk-add <json_file>                  Add multiple permissions from JSON file

Examples:
  python scripts/fga_manager.py add john@company.com 986bcb08-0cf8-4931-b28b-4b391c09fd8e
  python scripts/fga_manager.py list-user john@company.com
  python scripts/fga_manager.py list-agent 986bcb08-0cf8-4931-b28b-4b391c09fd8e
  python scripts/fga_manager.py bulk-add permissions.json

JSON File Format (for bulk-add):
{
  "writes": {
    "tuple_keys": [
      {
        "user": "user:john@company.com",
        "relation": "can_access",
        "object": "slack_app:986bcb08-0cf8-4931-b28b-4b391c09fd8e"
      }
    ]
  }
}
""")


async def main():
    """Main entry point"""
    if len(sys.argv) < 2:
        print_usage()
        sys.exit(1)
    
    command = sys.argv[1].lower()
    
    if command in ['help', '--help', '-h']:
        print_usage()
        sys.exit(0)
    
    # Initialize FGA Manager
    manager = FGAManager()
    if not await manager.initialize():
        sys.exit(1)
    
    print()
    
    # Execute command
    if command == 'add':
        if len(sys.argv) < 4:
            print("❌ Usage: add <user_email> <agent_id>")
            sys.exit(1)
        user_email = sys.argv[2]
        agent_id = sys.argv[3]
        success = await manager.add_permission(user_email, agent_id)
        sys.exit(0 if success else 1)
    
    elif command == 'remove':
        if len(sys.argv) < 4:
            print("❌ Usage: remove <user_email> <agent_id>")
            sys.exit(1)
        user_email = sys.argv[2]
        agent_id = sys.argv[3]
        success = await manager.remove_permission(user_email, agent_id)
        sys.exit(0 if success else 1)
    
    elif command == 'list-user':
        if len(sys.argv) < 3:
            print("❌ Usage: list-user <user_email>")
            sys.exit(1)
        user_email = sys.argv[2]
        await manager.list_user_permissions(user_email)
        sys.exit(0)
    
    elif command == 'list-agent':
        if len(sys.argv) < 3:
            print("❌ Usage: list-agent <agent_id>")
            sys.exit(1)
        agent_id = sys.argv[2]
        await manager.list_agent_users(agent_id)
        sys.exit(0)
    
    elif command == 'bulk-add':
        if len(sys.argv) < 3:
            print("❌ Usage: bulk-add <json_file>")
            sys.exit(1)
        json_file = sys.argv[2]
        success = await manager.bulk_add_permissions(json_file)
        sys.exit(0 if success else 1)
    
    else:
        print(f"❌ Unknown command: {command}")
        print_usage()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
