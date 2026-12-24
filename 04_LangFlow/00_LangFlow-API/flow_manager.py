#!/usr/bin/env python3
"""
LangFlow Flow Manager Script

This script provides functionality to:
1. Remove all flows from LangFlow
2. Import all flows from a specified folder
3. Export/backup all flows from LangFlow

Usage:
    python flow_manager.py delete
    python flow_manager.py import <folder_path>
    python flow_manager.py backup <backup_folder>

Requirements:
    - LangFlow instance running on http://localhost:7860 (or set LANGFLOW_BASE_URL)
    - LANGFLOW_API_KEY only if your instance requires authentication. The course
      setup (see ../README.md) runs with LANGFLOW_AUTO_LOGIN=true and
      LANGFLOW_SKIP_AUTH_AUTO_LOGIN=true, so no API key is needed.

Note: LangFlow flow files do not contain credentials. The Agent / Language Model
nodes reference the global variable OPENAI_API_KEY, which LangFlow creates on
startup from the OPENAI_API_KEY environment variable (see ../docker-compose.yml).
"""

import requests
import json
import sys
import os
import glob
from typing import List, Dict
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


class LangFlowManager:
    def __init__(self, base_url: str = None, api_key: str = None):
        """
        Initialize LangFlow API client

        Args:
            base_url: Your LangFlow instance URL (defaults to http://localhost:7860)
            api_key: API key for authentication (optional - the course setup runs
                     LangFlow in keyless AUTO_LOGIN mode)
        """
        self.base_url = (
            base_url or os.getenv("LANGFLOW_BASE_URL", "http://localhost:7860")
        ).rstrip("/")
        self.api_key = api_key or os.getenv("LANGFLOW_API_KEY")

        self.session = requests.Session()
        if self.api_key:
            self.session.headers.update({"x-api-key": self.api_key})

        # Test connection
        self._test_connection()

    def _test_connection(self) -> None:
        """Test connection to LangFlow API"""
        try:
            response = self.session.get(
                f"{self.base_url}/api/v1/flows/",
                params={
                    "get_all": "true",
                    "header_flows": "true",
                    "remove_example_flows": "true",
                },
            )
            if response.status_code in (401, 403):
                raise Exception(
                    "Authentication failed - set LANGFLOW_API_KEY in .env "
                    "(create one under Settings -> Langflow API Keys)"
                )
            elif response.status_code != 200:
                raise Exception(
                    f"Failed to connect to LangFlow (HTTP {response.status_code})"
                )
            print(f"✓ Connected to LangFlow at {self.base_url}")
        except requests.exceptions.RequestException as e:
            raise Exception(f"Failed to connect to LangFlow: {e}")

    def get_all_flows(self) -> List[Dict]:
        """Fetch all flows from LangFlow.

        remove_example_flows=true keeps LangFlow's built-in starter examples out
        of the list, so delete/backup only touch flows the user created.
        """
        response = self.session.get(
            f"{self.base_url}/api/v1/flows/",
            params={
                "get_all": "true",
                "header_flows": "true",
                "remove_example_flows": "true",
            },
        )
        if response.status_code != 200:
            raise Exception(
                f"Failed to fetch flows: {response.status_code} - {response.text}"
            )

        data = response.json()
        return data if isinstance(data, list) else []

    def get_flow_by_id(self, flow_id: str) -> Dict:
        """Get a single flow by ID with full details"""
        url = f"{self.base_url}/api/v1/flows/{flow_id}"

        response = self.session.get(url)
        if response.status_code != 200:
            raise Exception(
                f"Failed to fetch flow {flow_id}: {response.status_code} - {response.text}"
            )

        return response.json()

    def export_all_flows(self, export_folder: str) -> Dict:
        """Export all flows to a folder"""
        if not os.path.exists(export_folder):
            os.makedirs(export_folder)
            print(f"Created export folder: {export_folder}")

        flows = self.get_all_flows()

        if not flows:
            print("No flows found to export")
            return {"total": 0, "exported": 0, "failed": 0, "results": []}

        print(f"Exporting {len(flows)} flows to {export_folder}...")

        exported_count = 0
        failed_count = 0
        results = []

        for flow in flows:
            flow_id = flow.get("id")
            flow_name = flow.get("name", "Unknown")

            try:
                # Get full flow details
                full_flow = self.get_flow_by_id(flow_id)

                # Create a safe filename
                safe_name = "".join(
                    c if c.isalnum() or c in (" ", "-", "_") else "_"
                    for c in flow_name
                )
                safe_name = safe_name.replace(" ", "_").strip("_")
                filename = f"{safe_name}_{flow_id}.json"
                filepath = os.path.join(export_folder, filename)

                # Save flow to file
                with open(filepath, "w", encoding="utf-8") as f:
                    json.dump(full_flow, f, indent=2, ensure_ascii=False)

                print(f"✓ Exported: {flow_name} -> {filename}")
                exported_count += 1

                results.append(
                    {
                        "flow_name": flow_name,
                        "flow_id": flow_id,
                        "filename": filename,
                        "success": True,
                    }
                )

            except Exception as e:
                print(f"✗ Failed to export {flow_name}: {e}")
                failed_count += 1

                results.append(
                    {
                        "flow_name": flow_name,
                        "flow_id": flow_id,
                        "success": False,
                        "error": str(e),
                    }
                )

        # Summary
        print(f"\n{'='*50}")
        print("Export Summary:")
        print(f"  Total flows: {len(flows)}")
        print(f"  Successfully exported: {exported_count}")
        if failed_count > 0:
            print(f"  Failed: {failed_count}")
        print(f"  Export folder: {export_folder}")
        print(f"{'='*50}")

        return {
            "total": len(flows),
            "exported": exported_count,
            "failed": failed_count,
            "results": results,
        }

    def backup_all_flows(self, backup_folder: str) -> Dict:
        """Backup all flows to a folder"""
        if not os.path.exists(backup_folder):
            os.makedirs(backup_folder)
            print(f"Created backup folder: {backup_folder}")

        print("Starting LangFlow flow backup...")
        print("=" * 50)

        # Export flows directly to backup folder (no subfolder needed)
        flow_result = self.export_all_flows(backup_folder)

        # Create a backup summary
        summary_path = os.path.join(backup_folder, "backup_summary.json")
        backup_summary = {
            "backup_date": "auto-generated",
            "langflow_instance": self.base_url,
            "flows": flow_result,
            "total_items": flow_result["total"],
            "successfully_backed_up": flow_result["exported"],
        }

        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(backup_summary, f, indent=2, ensure_ascii=False)

        print(f"\n{'='*50}")
        print("FLOW BACKUP SUMMARY:")
        print(f"  Flows: {flow_result['exported']}/{flow_result['total']} exported")
        print(f"  Backup folder: {backup_folder}")
        print(f"  Summary file: backup_summary.json")
        print(f"{'='*50}")

        return backup_summary

    def delete_flow(self, flow_id: str) -> bool:
        """Delete a single flow by ID"""
        url = f"{self.base_url}/api/v1/flows/{flow_id}"

        response = self.session.delete(url)
        return response.status_code == 200

    def delete_all_flows(self, confirm: bool = False) -> Dict:
        """Delete all flows"""
        flows = self.get_all_flows()

        if not flows:
            print("No flows found to delete")
            return {"total": 0, "deleted": 0, "failed": 0}

        if not confirm:
            print(f"\nFound {len(flows)} flows:")
            # Show first 10 flows safely
            flows_to_show = flows[:10] if len(flows) > 10 else flows
            for flow in flows_to_show:
                flow_name = flow.get("name", "Unknown")
                flow_id = flow.get("id", "Unknown")
                print(f"  - {flow_name} (ID: {flow_id})")
            if len(flows) > 10:
                print(f"  ... and {len(flows) - 10} more")

            user_input = input(
                f"\nAre you sure you want to delete ALL {len(flows)} flows? This cannot be undone! (yes/no): "
            )
            if user_input.lower() not in ["yes", "y"]:
                print("Operation cancelled")
                return {"total": len(flows), "deleted": 0, "failed": 0}

        flow_ids = [flow["id"] for flow in flows]

        print(f"\nDeleting {len(flows)} flows...")

        # Batch delete: DELETE /api/v1/flows/ with a JSON array of flow IDs
        response = self.session.delete(
            f"{self.base_url}/api/v1/flows/", json=flow_ids
        )

        if response.status_code == 200:
            deleted_count = len(flow_ids)
            failed_count = 0
            for flow in flows:
                print(f"✓ Deleted: {flow['name']} (ID: {flow['id']})")
        else:
            # Fall back to deleting one by one
            print(
                f"Batch delete failed ({response.status_code}), deleting one by one..."
            )
            deleted_count = 0
            failed_count = 0
            for flow in flows:
                if self.delete_flow(flow["id"]):
                    deleted_count += 1
                    print(f"✓ Deleted: {flow['name']} (ID: {flow['id']})")
                else:
                    failed_count += 1
                    print(f"✗ Failed to delete: {flow['name']} (ID: {flow['id']})")

        result = {
            "total": len(flows),
            "deleted": deleted_count,
            "failed": failed_count,
        }

        print(f"\nDeletion complete:")
        print(f"  Total flows: {result['total']}")
        print(f"  Successfully deleted: {result['deleted']}")
        if result["failed"] > 0:
            print(f"  Failed to delete: {result['failed']}")

        return result

    def clean_flow_json(self, flow_data: Dict) -> Dict:
        """Clean flow JSON for import by removing problematic fields.

        Keeps only the fields the FlowCreate API accepts and drops the exported
        `id` (and version metadata) so the server assigns a fresh UUID.
        """
        cleaned = {
            "name": flow_data.get("name", "Imported Flow"),
            "description": flow_data.get("description", ""),
            "data": flow_data.get("data", {}),
            "is_component": flow_data.get("is_component", False),
            "endpoint_name": flow_data.get("endpoint_name"),
            "tags": flow_data.get("tags"),
        }

        return cleaned

    def validate_flow_file(self, file_path: str) -> bool:
        """Validate that a file contains valid JSON flow data"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Basic validation - must have name and data (the node graph)
            if not isinstance(data, dict):
                return False
            if "name" not in data or "data" not in data:
                return False

            return True
        except (json.JSONDecodeError, IOError):
            return False

    def import_flow(self, flow_data: Dict) -> Dict:
        """Import a single flow"""
        url = f"{self.base_url}/api/v1/flows/"

        # Clean the flow data
        cleaned_data = self.clean_flow_json(flow_data)

        response = self.session.post(url, json=cleaned_data)
        return {
            "status_code": response.status_code,
            "success": response.status_code in [200, 201],
            "response": (
                response.json() if response.status_code in [200, 201] else response.text
            ),
            "flow_name": cleaned_data["name"],
        }

    def import_flows_from_folder(self, folder_path: str) -> Dict:
        """Import all JSON flow files from a folder and its subfolders recursively"""
        if not os.path.exists(folder_path):
            raise FileNotFoundError(f"Folder '{folder_path}' does not exist")

        # Find all JSON files recursively in folder and subfolders
        # (skip backup_summary.json so a backup folder can be re-imported as-is)
        json_files = [
            f
            for f in glob.glob(
                os.path.join(folder_path, "**", "*.json"), recursive=True
            )
            if os.path.basename(f) != "backup_summary.json"
        ]

        if not json_files:
            print(f"No JSON files found in {folder_path} or its subfolders")
            return {"total": 0, "success": 0, "failed": 0, "results": []}

        print(
            f"Found {len(json_files)} JSON file(s) to process (searching recursively)"
        )

        results = []
        success_count = 0
        failed_count = 0

        for file_path in sorted(json_files):
            filename = os.path.basename(file_path)
            # Show relative path from the base folder for better context
            relative_path = os.path.relpath(file_path, folder_path)
            print(f"\nProcessing: {relative_path}")

            # Validate file
            if not self.validate_flow_file(file_path):
                print(f"✗ Invalid JSON or flow format: {relative_path}")
                failed_count += 1
                results.append(
                    {
                        "file": relative_path,
                        "success": False,
                        "error": "Invalid JSON or flow format",
                    }
                )
                continue

            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    flow_data = json.load(f)

                # Import the flow
                result = self.import_flow(flow_data)

                if result["success"]:
                    print(f"✓ Successfully imported: {result['flow_name']}")
                    if (
                        isinstance(result["response"], dict)
                        and "id" in result["response"]
                    ):
                        print(f"  Flow ID: {result['response']['id']}")
                    success_count += 1
                else:
                    print(f"✗ Failed to import: {result['flow_name']}")
                    print(f"  Error ({result['status_code']}): {result['response']}")
                    failed_count += 1

                results.append(
                    {
                        "file": relative_path,
                        "flow_name": result["flow_name"],
                        "success": result["success"],
                        "status_code": result["status_code"],
                    }
                )

            except Exception as e:
                print(f"✗ Error processing {relative_path}: {e}")
                failed_count += 1
                results.append(
                    {"file": relative_path, "success": False, "error": str(e)}
                )

        # Summary
        print(f"\n{'='*50}")
        print("Import Summary:")
        print(f"  Total files: {len(json_files)}")
        print(f"  Successfully processed: {success_count}")
        if failed_count > 0:
            print(f"  Failed: {failed_count}")
        print(f"{'='*50}")

        return {
            "total": len(json_files),
            "success": success_count,
            "failed": failed_count,
            "results": results,
        }


def show_usage():
    """Show usage information"""
    print("LangFlow Flow Manager")
    print("=====================")
    print()
    print("This script can manage LangFlow flows: delete, import, and backup.")
    print()
    print("Usage:")
    print("  Flow Operations:")
    print(
        "    python flow_manager.py delete                          - Delete all flows"
    )
    print(
        "    python flow_manager.py import <folder_path>            - Import flows from folder"
    )
    print()
    print("  Backup Operations:")
    print(
        "    python flow_manager.py backup <backup_folder>          - Backup all flows"
    )
    print()
    print("Configuration:")
    print("  Set environment variables or create .env file:")
    print(
        "  - LANGFLOW_BASE_URL: Your LangFlow instance URL (optional, defaults to http://localhost:7860)"
    )
    print(
        "  - LANGFLOW_API_KEY: Your LangFlow API key (only needed if your instance requires auth;"
    )
    print("    the course setup runs in keyless AUTO_LOGIN mode)")
    print()
    print("Examples:")
    print("  python flow_manager.py backup ./langflow_backup")
    print("  python flow_manager.py import ../02_Basics")
    print("  python flow_manager.py import ../03-Agents")
    print("  python flow_manager.py delete")
    print()
    print(
        "Note: API keys are not stored in flow files. The flows reference the global"
    )
    print(
        "variable OPENAI_API_KEY, created from the env var of the LangFlow container."
    )
    print()


def main():
    # Parse command line arguments
    if len(sys.argv) < 2 or sys.argv[1] in ["-h", "--help"]:
        show_usage()
        sys.exit(0)

    command = sys.argv[1].lower()

    try:
        # Initialize the flow manager
        manager = LangFlowManager()

        if command == "delete":
            result = manager.delete_all_flows()

        elif command == "import":
            if len(sys.argv) < 3:
                print("Error: Folder path required for import command")
                print("Usage: python flow_manager.py import <folder_path>")
                sys.exit(1)

            folder_path = sys.argv[2]
            result = manager.import_flows_from_folder(folder_path)

        elif command == "backup":
            if len(sys.argv) < 3:
                print("Error: Backup folder path required for backup command")
                print("Usage: python flow_manager.py backup <backup_folder>")
                sys.exit(1)

            backup_folder = sys.argv[2]
            result = manager.backup_all_flows(backup_folder)

        else:
            print(f"Unknown command: {command}")
            show_usage()
            sys.exit(1)

    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
