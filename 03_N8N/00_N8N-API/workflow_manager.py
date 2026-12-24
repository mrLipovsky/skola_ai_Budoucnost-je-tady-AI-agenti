#!/usr/bin/env python3
"""
N8N Workflow & Credential Manager Script

This script provides functionality to:
1. Remove all workflows from N8N
2. Import all workflows from a specified folder
3. Export/backup all workflows from N8N
4. Create credentials from a config file (fill in your API keys, run once)

Usage:
    python workflow_manager.py delete
    python workflow_manager.py import <folder_path>
    python workflow_manager.py backup <backup_folder>
    python workflow_manager.py credentials <config_path> [--dry-run]

Requirements:
    - N8N API Key set in .env file or N8N_API_KEY environment variable
    - N8N instance running on http://localhost:5678 (or set N8N_BASE_URL)

Note: Credential backup is not supported by N8N API
"""

import requests
import json
import sys
import os
import glob
from typing import List, Dict, Optional
from dotenv import load_dotenv

try:
    import yaml
except ImportError:  # pragma: no cover - guides the user to install the dependency
    yaml = None

# Token used in the credentials config template to mark a value that still
# needs to be filled in. Any credential whose data still contains this token
# (or an empty value) is skipped instead of being created.
UNFILLED_TOKEN = "CHANGE_ME"

# Load environment variables
load_dotenv()


class N8NWorkflowManager:
    def __init__(self, base_url: str = None, api_key: str = None):
        """
        Initialize N8N API client

        Args:
            base_url: Your n8n instance URL (defaults to http://localhost:5678)
            api_key: API key for authentication (gets from env if not provided)
        """
        self.base_url = (
            base_url or os.getenv("N8N_BASE_URL", "http://localhost:5678")
        ).rstrip("/")
        self.api_key = api_key or os.getenv("N8N_API_KEY")

        if not self.api_key:
            raise ValueError(
                "N8N_API_KEY must be provided or set in environment variables"
            )

        self.session = requests.Session()
        self.session.headers.update({"X-N8N-API-KEY": self.api_key})

        # Test connection
        self._test_connection()

    def _test_connection(self) -> None:
        """Test connection to N8N API"""
        try:
            response = self.session.get(f"{self.base_url}/api/v1/workflows?limit=1")
            if response.status_code == 401:
                raise Exception("Authentication failed - check your API key")
            elif response.status_code != 200:
                raise Exception(
                    f"Failed to connect to N8N (HTTP {response.status_code})"
                )
            print(f"✓ Connected to N8N at {self.base_url}")
        except requests.exceptions.RequestException as e:
            raise Exception(f"Failed to connect to N8N: {e}")

    def get_all_workflows(self) -> List[Dict]:
        """Fetch all workflows from n8n with pagination"""
        all_workflows = []
        cursor = None

        while True:
            # Build URL with pagination
            url = f"{self.base_url}/api/v1/workflows"
            params = {"limit": 100}  # Get 100 at a time
            if cursor:
                params["cursor"] = cursor

            response = self.session.get(url, params=params)
            if response.status_code != 200:
                raise Exception(
                    f"Failed to fetch workflows: {response.status_code} - {response.text}"
                )

            data = response.json()

            # Handle both array response and paginated response
            if isinstance(data, list):
                # Old API format - just return the list
                return data
            elif isinstance(data, dict):
                # New API format with pagination or different structure
                if "data" in data:
                    workflows = data.get("data", [])
                    all_workflows.extend(workflows)

                    # Check if there are more pages
                    next_cursor = data.get("nextCursor")
                    if not next_cursor:
                        break
                    cursor = next_cursor
                else:
                    # Maybe the workflows are directly in the dict response
                    # Check if it looks like pagination metadata
                    if any(key in data for key in ["count", "total", "workflows"]):
                        workflows = data.get("workflows", data.get("data", []))
                        all_workflows.extend(workflows)
                        break
                    else:
                        # Unknown format, return what we have
                        return []
            else:
                # Fallback - try to get data as array
                all_workflows = data if isinstance(data, list) else []
                break

        return all_workflows

    def get_workflow_by_id(self, workflow_id: str) -> Dict:
        """Get a single workflow by ID with full details"""
        url = f"{self.base_url}/api/v1/workflows/{workflow_id}"

        response = self.session.get(url)
        if response.status_code != 200:
            raise Exception(
                f"Failed to fetch workflow {workflow_id}: {response.status_code} - {response.text}"
            )

        return response.json()

    def export_all_workflows(self, export_folder: str) -> Dict:
        """Export all workflows to a folder"""
        if not os.path.exists(export_folder):
            os.makedirs(export_folder)
            print(f"Created export folder: {export_folder}")

        workflows = self.get_all_workflows()

        if not workflows:
            print("No workflows found to export")
            return {"total": 0, "exported": 0, "failed": 0, "results": []}

        print(f"Exporting {len(workflows)} workflows to {export_folder}...")

        exported_count = 0
        failed_count = 0
        results = []

        for workflow in workflows:
            workflow_id = workflow.get("id")
            workflow_name = workflow.get("name", "Unknown")

            try:
                # Get full workflow details
                full_workflow = self.get_workflow_by_id(workflow_id)

                # Create a safe filename
                safe_name = "".join(
                    c if c.isalnum() or c in (" ", "-", "_") else "_"
                    for c in workflow_name
                )
                safe_name = safe_name.replace(" ", "_").strip("_")
                filename = f"{safe_name}_{workflow_id}.json"
                filepath = os.path.join(export_folder, filename)

                # Save workflow to file
                with open(filepath, "w", encoding="utf-8") as f:
                    json.dump(full_workflow, f, indent=2, ensure_ascii=False)

                print(f"✓ Exported: {workflow_name} -> {filename}")
                exported_count += 1

                results.append(
                    {
                        "workflow_name": workflow_name,
                        "workflow_id": workflow_id,
                        "filename": filename,
                        "success": True,
                    }
                )

            except Exception as e:
                print(f"✗ Failed to export {workflow_name}: {e}")
                failed_count += 1

                results.append(
                    {
                        "workflow_name": workflow_name,
                        "workflow_id": workflow_id,
                        "success": False,
                        "error": str(e),
                    }
                )

        # Summary
        print(f"\n{'='*50}")
        print("Export Summary:")
        print(f"  Total workflows: {len(workflows)}")
        print(f"  Successfully exported: {exported_count}")
        if failed_count > 0:
            print(f"  Failed: {failed_count}")
        print(f"  Export folder: {export_folder}")
        print(f"{'='*50}")

        return {
            "total": len(workflows),
            "exported": exported_count,
            "failed": failed_count,
            "results": results,
        }

    def backup_all_workflows(self, backup_folder: str) -> Dict:
        """Backup all workflows to a folder"""
        if not os.path.exists(backup_folder):
            os.makedirs(backup_folder)
            print(f"Created backup folder: {backup_folder}")

        print("Starting N8N workflow backup...")
        print("=" * 50)

        # Export workflows directly to backup folder (no subfolder needed)
        workflow_result = self.export_all_workflows(backup_folder)

        # Create a backup summary
        summary_path = os.path.join(backup_folder, "backup_summary.json")
        backup_summary = {
            "backup_date": "auto-generated",
            "n8n_instance": self.base_url,
            "workflows": workflow_result,
            "total_items": workflow_result["total"],
            "successfully_backed_up": workflow_result["exported"],
        }

        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(backup_summary, f, indent=2, ensure_ascii=False)

        print(f"\n{'='*50}")
        print("WORKFLOW BACKUP SUMMARY:")
        print(
            f"  Workflows: {workflow_result['exported']}/{workflow_result['total']} exported"
        )
        print(f"  Backup folder: {backup_folder}")
        print(f"  Summary file: backup_summary.json")
        print(f"{'='*50}")

        return backup_summary

    def delete_workflow(self, workflow_id: str) -> bool:
        """Delete a single workflow by ID"""
        url = f"{self.base_url}/api/v1/workflows/{workflow_id}"

        response = self.session.delete(url)
        return response.status_code == 200

    def delete_all_workflows(self, confirm: bool = False) -> Dict:
        """Delete all workflows"""
        workflows = self.get_all_workflows()

        if not workflows:
            print("No workflows found to delete")
            return {"total": 0, "deleted": 0, "failed": 0}

        if not confirm:
            print(f"\nFound {len(workflows)} workflows:")
            # Show first 10 workflows safely
            workflows_to_show = workflows[:10] if len(workflows) > 10 else workflows
            for workflow in workflows_to_show:
                workflow_name = workflow.get("name", "Unknown")
                workflow_id = workflow.get("id", "Unknown")
                print(f"  - {workflow_name} (ID: {workflow_id})")
            if len(workflows) > 10:
                print(f"  ... and {len(workflows) - 10} more")

            user_input = input(
                f"\nAre you sure you want to delete ALL {len(workflows)} workflows? This cannot be undone! (yes/no): "
            )
            if user_input.lower() not in ["yes", "y"]:
                print("Operation cancelled")
                return {"total": len(workflows), "deleted": 0, "failed": 0}

        deleted_count = 0
        failed_count = 0

        print(f"\nDeleting {len(workflows)} workflows...")
        for workflow in workflows:
            workflow_id = workflow["id"]
            workflow_name = workflow["name"]

            if self.delete_workflow(workflow_id):
                deleted_count += 1
                print(f"✓ Deleted: {workflow_name} (ID: {workflow_id})")
            else:
                failed_count += 1
                print(f"✗ Failed to delete: {workflow_name} (ID: {workflow_id})")

        result = {
            "total": len(workflows),
            "deleted": deleted_count,
            "failed": failed_count,
        }

        print(f"\nDeletion complete:")
        print(f"  Total workflows: {result['total']}")
        print(f"  Successfully deleted: {result['deleted']}")
        if result["failed"] > 0:
            print(f"  Failed to delete: {result['failed']}")

        return result

    def get_all_credentials(self) -> List[Dict]:
        """Fetch all credentials (id, name, type - never the secrets) with pagination"""
        all_credentials = []
        cursor = None

        while True:
            url = f"{self.base_url}/api/v1/credentials"
            params = {"limit": 100}
            if cursor:
                params["cursor"] = cursor

            response = self.session.get(url, params=params)
            if response.status_code != 200:
                raise Exception(
                    f"Failed to fetch credentials: {response.status_code} - {response.text}"
                )

            data = response.json()
            all_credentials.extend(data.get("data", []))

            cursor = data.get("nextCursor")
            if not cursor:
                break

        return all_credentials

    @staticmethod
    def link_credentials(workflow_data: Dict, credentials: List[Dict]) -> List[str]:
        """Point every node's credential reference at a credential in this instance.

        Credential IDs are generated per n8n instance, so the IDs saved in a
        workflow file never exist in a fresh n8n. A reference is matched by
        credential type + name first, then falls back to the only credential of
        that type. Returns a warning for every reference that stays unmatched.
        """
        by_type: Dict[str, List[Dict]] = {}
        for cred in credentials:
            by_type.setdefault(cred["type"], []).append(cred)

        warnings = []
        for node in workflow_data.get("nodes", []):
            for cred_type, ref in (node.get("credentials") or {}).items():
                candidates = by_type.get(cred_type, [])
                if any(c["id"] == ref.get("id") for c in candidates):
                    continue  # already points at an existing credential

                match = next(
                    (c for c in candidates if c["name"] == ref.get("name")), None
                )
                if match is None and len(candidates) == 1:
                    match = candidates[0]

                if match is None:
                    warnings.append(
                        f"{node.get('name')}: no '{cred_type}' credential "
                        f"named '{ref.get('name')}' - select one in the n8n UI"
                    )
                    continue

                node["credentials"][cred_type] = {
                    "id": match["id"],
                    "name": match["name"],
                }

        return warnings

    def create_credential(self, name: str, cred_type: str, data: Dict) -> Dict:
        """Create a single credential via the n8n API.

        Sends POST /api/v1/credentials with {name, type, data}. n8n encrypts the
        data at rest and returns the generated credential id.
        """
        url = f"{self.base_url}/api/v1/credentials"
        payload = {"name": name, "type": cred_type, "data": data}

        response = self.session.post(url, json=payload)
        return {
            "status_code": response.status_code,
            "success": response.status_code in [200, 201],
            "response": (
                response.json()
                if response.status_code in [200, 201]
                else response.text
            ),
            "name": name,
            "type": cred_type,
        }

    @staticmethod
    def _credential_is_filled(data: Dict) -> bool:
        """Return True if every value in the credential data is filled in.

        A credential is considered unfilled (and therefore skipped) when any of
        its string values is empty or still contains the UNFILLED_TOKEN
        placeholder from the config template. Non-string values (numbers,
        booleans) are always considered filled.
        """
        for value in data.values():
            if isinstance(value, str):
                if value.strip() == "" or UNFILLED_TOKEN in value:
                    return False
        return True

    def create_credentials_from_config(
        self, config_path: str, dry_run: bool = False
    ) -> Dict:
        """Create every fully filled-in credential defined in a YAML config file.

        Credentials whose data still contains empty values or the
        `CHANGE_ME` placeholder are skipped, so users only provision the
        providers they actually configured.
        """
        if yaml is None:
            raise RuntimeError(
                "PyYAML is required to read the credentials config. "
                "Install it with: uv sync   (or: pip install pyyaml)"
            )

        if not os.path.exists(config_path):
            raise FileNotFoundError(f"Config file '{config_path}' does not exist")

        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f) or {}

        credentials = config.get("credentials", [])
        if not isinstance(credentials, list) or not credentials:
            print(f"No credentials defined in {config_path}")
            return {"total": 0, "created": 0, "skipped": 0, "failed": 0, "results": []}

        print(f"Found {len(credentials)} credential(s) in {config_path}")
        if dry_run:
            print("(dry run - nothing will be created)\n")

        created_count = 0
        skipped_count = 0
        failed_count = 0
        results = []

        for entry in credentials:
            name = entry.get("name", "Unnamed credential")
            cred_type = entry.get("type")
            data = entry.get("data", {}) or {}

            if not cred_type:
                print(f"✗ Skipping '{name}': missing 'type'")
                failed_count += 1
                results.append(
                    {"name": name, "success": False, "error": "missing 'type'"}
                )
                continue

            # Skip anything the user hasn't filled in yet.
            if not self._credential_is_filled(data):
                print(f"⏭  Skipped (not filled in): {name} ({cred_type})")
                skipped_count += 1
                results.append(
                    {"name": name, "type": cred_type, "skipped": True}
                )
                continue

            if dry_run:
                print(f"✓ Would create: {name} ({cred_type})")
                created_count += 1
                results.append(
                    {"name": name, "type": cred_type, "dry_run": True}
                )
                continue

            result = self.create_credential(name, cred_type, data)
            if result["success"]:
                cred_id = (
                    result["response"].get("id")
                    if isinstance(result["response"], dict)
                    else None
                )
                print(f"✓ Created: {name} ({cred_type}) -> id {cred_id}")
                created_count += 1
            else:
                print(f"✗ Failed to create {name} ({cred_type})")
                print(f"  Error ({result['status_code']}): {result['response']}")
                failed_count += 1
            results.append(result)

        # Summary
        print(f"\n{'='*50}")
        print("Credentials Summary:")
        print(f"  Total defined: {len(credentials)}")
        print(f"  {'Would create' if dry_run else 'Created'}: {created_count}")
        print(f"  Skipped (not filled in): {skipped_count}")
        if failed_count > 0:
            print(f"  Failed: {failed_count}")
        print(f"{'='*50}")
        if not dry_run and created_count > 0:
            print(
                "\nTip: credentials are created with new IDs. The `import` command "
                "links each workflow node to the credential with the same name, so "
                "create credentials first, then import the workflows."
            )

        return {
            "total": len(credentials),
            "created": created_count,
            "skipped": skipped_count,
            "failed": failed_count,
            "results": results,
        }

    def clean_workflow_json(self, workflow_data: Dict) -> Dict:
        """Clean workflow JSON for import by removing problematic fields"""
        cleaned = {
            "name": workflow_data.get("name", "Imported Workflow"),
            "nodes": [],
            "connections": workflow_data.get("connections", {}),
            "settings": workflow_data.get("settings", {}),
            "staticData": workflow_data.get("staticData", {}),
        }

        # Clean nodes by removing IDs
        for node in workflow_data.get("nodes", []):
            cleaned_node = dict(node)
            if "id" in cleaned_node:
                del cleaned_node["id"]
            cleaned["nodes"].append(cleaned_node)

        return cleaned

    def validate_workflow_file(self, file_path: str) -> bool:
        """Validate that a file contains valid JSON workflow data"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Basic validation - must have name and nodes
            if not isinstance(data, dict):
                return False
            if "name" not in data and "nodes" not in data:
                return False

            return True
        except (json.JSONDecodeError, IOError):
            return False

    def import_workflow(
        self, workflow_data: Dict, credentials: Optional[List[Dict]] = None
    ) -> Dict:
        """Import a single workflow, linking its nodes to existing credentials"""
        url = f"{self.base_url}/api/v1/workflows"

        # Clean the workflow data
        cleaned_data = self.clean_workflow_json(workflow_data)

        warnings = []
        if credentials is not None:
            warnings = self.link_credentials(cleaned_data, credentials)

        response = self.session.post(url, json=cleaned_data)
        return {
            "status_code": response.status_code,
            "success": response.status_code in [200, 201],
            "response": (
                response.json() if response.status_code in [200, 201] else response.text
            ),
            "workflow_name": cleaned_data["name"],
            "warnings": warnings,
        }

    # Nodes that call another workflow by ID (AI tool and plain node)
    SUB_WORKFLOW_NODE_TYPES = (
        "@n8n/n8n-nodes-langchain.toolWorkflow",
        "n8n-nodes-base.executeWorkflow",
    )

    def link_sub_workflows(self, imported: List[Dict]) -> None:
        """Point sub-workflow references of imported workflows at the new IDs.

        A reference like {"value": "<old id>", "cachedResultName": "4.1.2 SerApi
        workflow"} is matched by that name, first among the workflows of this
        import, then among all workflows of the instance.
        """
        by_name = {w["name"]: w["id"] for w in self.get_all_workflows()}
        by_name.update({w["name"]: w["id"] for w in imported})
        known_ids = set(by_name.values())

        for workflow in imported:
            changed = False
            for node in workflow.get("nodes", []):
                if node.get("type") not in self.SUB_WORKFLOW_NODE_TYPES:
                    continue
                ref = node.get("parameters", {}).get("workflowId")
                if not isinstance(ref, dict) or ref.get("value") in known_ids:
                    continue
                # An expression (for example "={{ $json.id }}") picks the workflow at runtime
                if str(ref.get("value", "")).startswith("="):
                    continue
                target = by_name.get(ref.get("cachedResultName"))
                if target is None:
                    print(
                        f"  ⚠ {workflow['name']} / {node['name']}: no workflow named "
                        f"'{ref.get('cachedResultName')}' - select it in the n8n UI"
                    )
                    continue
                ref.update({"value": target, "mode": "list"})
                changed = True
                print(
                    f"  ✓ {workflow['name']} / {node['name']} -> "
                    f"{ref['cachedResultName']} ({target})"
                )

            if changed:
                payload = {
                    key: workflow[key]
                    for key in ("name", "nodes", "connections", "settings")
                }
                response = self.session.put(
                    f"{self.base_url}/api/v1/workflows/{workflow['id']}", json=payload
                )
                if response.status_code != 200:
                    print(
                        f"  ✗ Could not update {workflow['name']}: "
                        f"{response.status_code} - {response.text}"
                    )

    def import_workflows_from_folder(self, folder_path: str) -> Dict:
        """Import all JSON workflow files from a folder and its subfolders recursively"""
        if not os.path.exists(folder_path):
            raise FileNotFoundError(f"Folder '{folder_path}' does not exist")

        # Find all JSON files recursively in folder and subfolders
        json_files = glob.glob(
            os.path.join(folder_path, "**", "*.json"), recursive=True
        )

        if not json_files:
            print(f"No JSON files found in {folder_path} or its subfolders")
            return {"total": 0, "success": 0, "failed": 0, "results": []}

        print(
            f"Found {len(json_files)} JSON file(s) to process (searching recursively)"
        )

        # Credentials are matched by name, so fetch the instance's list once
        try:
            credentials = self.get_all_credentials()
            print(f"Found {len(credentials)} credential(s) to link workflows to")
        except Exception as e:
            credentials = None
            print(f"⚠ Could not list credentials, nodes keep their saved IDs: {e}")

        results = []
        success_count = 0
        failed_count = 0

        for file_path in sorted(json_files):
            filename = os.path.basename(file_path)
            # Show relative path from the base folder for better context
            relative_path = os.path.relpath(file_path, folder_path)
            print(f"\nProcessing: {relative_path}")

            # Validate file
            if not self.validate_workflow_file(file_path):
                print(f"✗ Invalid JSON or workflow format: {relative_path}")
                failed_count += 1
                results.append(
                    {
                        "file": relative_path,
                        "success": False,
                        "error": "Invalid JSON or workflow format",
                    }
                )
                continue

            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    workflow_data = json.load(f)

                workflow_name = workflow_data.get("name", filename.replace(".json", ""))

                # Import the workflow
                result = self.import_workflow(workflow_data, credentials)

                if result["success"]:
                    print(f"✓ Successfully imported: {result['workflow_name']}")
                    if (
                        isinstance(result["response"], dict)
                        and "id" in result["response"]
                    ):
                        print(f"  Workflow ID: {result['response']['id']}")
                    for warning in result["warnings"]:
                        print(f"  ⚠ {warning}")
                    success_count += 1
                else:
                    print(f"✗ Failed to import: {result['workflow_name']}")
                    print(f"  Error ({result['status_code']}): {result['response']}")
                    failed_count += 1

                results.append(
                    {
                        "file": relative_path,
                        "workflow_name": result["workflow_name"],
                        "success": result["success"],
                        "status_code": result["status_code"],
                        "response": result["response"],
                    }
                )

            except Exception as e:
                print(f"✗ Error processing {relative_path}: {e}")
                failed_count += 1
                results.append(
                    {"file": relative_path, "success": False, "error": str(e)}
                )

        # Sub-workflow references hold workflow IDs, and the import gave every
        # workflow a new one - so point them at the new IDs (matched by name)
        imported = [
            r["response"]
            for r in results
            if r.get("success") and isinstance(r.get("response"), dict)
        ]
        self.link_sub_workflows(imported)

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
    print("N8N Workflow Manager")
    print("===================")
    print()
    print("This script can manage N8N workflows: delete, import, and backup.")
    print()
    print("Usage:")
    print("  Workflow Operations:")
    print(
        "    python workflow_manager.py delete                          - Delete all workflows"
    )
    print(
        "    python workflow_manager.py import <folder_path>            - Import workflows from folder"
    )
    print()
    print("  Backup Operations:")
    print(
        "    python workflow_manager.py backup <backup_folder>          - Backup all workflows"
    )
    print()
    print("  Credential Operations:")
    print(
        "    python workflow_manager.py credentials <config_path>       - Create credentials from a config file"
    )
    print(
        "    python workflow_manager.py credentials <config_path> --dry-run  - Preview without creating"
    )
    print()
    print("Configuration:")
    print("  Set environment variables or create .env file:")
    print("  - N8N_API_KEY: Your n8n API key (required)")
    print(
        "  - N8N_BASE_URL: Your n8n instance URL (optional, defaults to http://localhost:5678)"
    )
    print()
    print("Examples:")
    print("  python workflow_manager.py backup ./n8n_backup")
    print("  python workflow_manager.py import ../02_Workflows/01-flow")
    print("  python workflow_manager.py delete")
    print("  python workflow_manager.py credentials credentials.config.yml")
    print()
    print(
        "Note: Credential backup is not supported by N8N API - manual documentation required."
    )
    print()


def main():
    # Parse command line arguments
    if len(sys.argv) < 2 or sys.argv[1] in ["-h", "--help"]:
        show_usage()
        sys.exit(0)

    command = sys.argv[1].lower()

    try:
        # Initialize the workflow manager
        manager = N8NWorkflowManager()

        if command == "delete":
            result = manager.delete_all_workflows()

        elif command == "import":
            if len(sys.argv) < 3:
                print("Error: Folder path required for import command")
                print("Usage: python workflow_manager.py import <folder_path>")
                sys.exit(1)

            folder_path = sys.argv[2]
            result = manager.import_workflows_from_folder(folder_path)

        elif command == "backup":
            if len(sys.argv) < 3:
                print("Error: Backup folder path required for backup command")
                print("Usage: python workflow_manager.py backup <backup_folder>")
                sys.exit(1)

            backup_folder = sys.argv[2]
            result = manager.backup_all_workflows(backup_folder)

        elif command == "credentials":
            if len(sys.argv) < 3:
                print("Error: Config file path required for credentials command")
                print(
                    "Usage: python workflow_manager.py credentials <config_path> [--dry-run]"
                )
                sys.exit(1)

            config_path = sys.argv[2]
            dry_run = "--dry-run" in sys.argv[3:]
            result = manager.create_credentials_from_config(
                config_path, dry_run=dry_run
            )

        else:
            print(f"Unknown command: {command}")
            show_usage()
            sys.exit(1)

    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
