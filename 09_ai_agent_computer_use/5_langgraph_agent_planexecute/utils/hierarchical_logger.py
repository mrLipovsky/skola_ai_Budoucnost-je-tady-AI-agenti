"""
Hierarchical logging system for Plan-Execute agent.
Organizes logs by Big Cycles -> Node Steps -> Small Cycles
"""

import base64
import json
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image


class HierarchicalLogger:
    """Logger that maintains hierarchical structure: Big Cycles -> Node Steps -> Small Cycles"""
    
    def __init__(self, session_id: str, log_dir: str = "agent_logs_planexecute"):
        self.session_id = session_id
        self.log_dir = Path(log_dir)
        self.session_dir = self.log_dir / session_id
        self.session_dir.mkdir(parents=True, exist_ok=True)
        
        # Current position in hierarchy
        self.current_big_cycle = 0
        self.current_node_step = 0
        self.current_small_cycle = 0
        
        # Track node types for proper folder naming
        self.node_type_mapping = {
            "plan": "1_plan",
            "execute": "2_execute", 
            "replan": "3_replan"
        }
        
        # Session metadata
        self.session_metadata = {
            "session_id": session_id,
            "start_time": datetime.now().isoformat(),
            "big_cycles": {},
            "total_big_cycles": 0,
            "total_node_steps": 0,
            "total_small_cycles": 0,
            "task_completed": False
        }
        
        self._save_session_metadata()
    
    def _save_session_metadata(self):
        """Save session metadata to file."""
        metadata_file = self.session_dir / "session_metadata.json"
        with open(metadata_file, "w", encoding="utf-8") as f:
            json.dump(self.session_metadata, f, indent=2, ensure_ascii=False)
    
    def _save_screenshot(self, screenshot_b64: str, file_path: Path):
        """Save a base64 encoded screenshot to file."""
        try:
            img_data = base64.b64decode(screenshot_b64)
            img = Image.open(BytesIO(img_data))
            img.save(file_path, "PNG")
        except Exception as e:
            print(f"⚠️ Failed to save screenshot: {e}")
    
    def start_big_cycle(self, cycle_number: int):
        """Start a new big cycle."""
        self.current_big_cycle = cycle_number
        self.current_node_step = 0
        self.current_small_cycle = 0
        
        # Create big cycle directory
        cycle_dir = self.session_dir / f"big_cycle_{cycle_number:02d}"
        cycle_dir.mkdir(exist_ok=True)
        
        # Initialize big cycle metadata
        self.session_metadata["big_cycles"][str(cycle_number)] = {
            "start_time": datetime.now().isoformat(),
            "node_steps": {},
            "total_node_steps": 0,
            "total_small_cycles": 0
        }
        self.session_metadata["total_big_cycles"] = cycle_number
        self._save_session_metadata()
        
        return cycle_dir
    
    def start_node_step(self, node_name: str, step_number: int, big_cycle: int | None = None) -> Path:
        """Start a new node step within current big cycle."""
        # If big_cycle is provided and different from current, start new big cycle
        if big_cycle is not None and big_cycle != self.current_big_cycle:
            self.start_big_cycle(big_cycle)
        
        self.current_node_step = step_number
        self.current_small_cycle = 0
        
        # Get node folder name with ordering prefix
        node_folder = self.node_type_mapping.get(node_name, f"x_{node_name}")
        
        # Create node step directory
        cycle_dir = self.session_dir / f"big_cycle_{self.current_big_cycle:02d}"
        node_dir = cycle_dir / f"node_step_{step_number:03d}_{node_folder}"
        node_dir.mkdir(parents=True, exist_ok=True)
        
        # Update metadata
        cycle_meta = self.session_metadata["big_cycles"][str(self.current_big_cycle)]
        cycle_meta["node_steps"][str(step_number)] = {
            "node_name": node_name,
            "start_time": datetime.now().isoformat(),
            "small_cycles": {} if node_name == "execute" else None
        }
        cycle_meta["total_node_steps"] = step_number
        self.session_metadata["total_node_steps"] = step_number
        self._save_session_metadata()
        
        return node_dir
    
    def start_small_cycle(self, cycle_number: int) -> Path:
        """Start a new small cycle within execute node."""
        self.current_small_cycle = cycle_number
        
        # Create small cycle directory
        cycle_dir = self.session_dir / f"big_cycle_{self.current_big_cycle:02d}"
        node_dir = cycle_dir / f"node_step_{self.current_node_step:03d}_2_execute"
        small_cycle_dir = node_dir / f"small_cycle_{cycle_number:02d}"
        small_cycle_dir.mkdir(parents=True, exist_ok=True)
        
        # Update metadata
        cycle_meta = self.session_metadata["big_cycles"][str(self.current_big_cycle)]
        node_meta = cycle_meta["node_steps"][str(self.current_node_step)]
        if node_meta["small_cycles"] is not None:
            node_meta["small_cycles"][str(cycle_number)] = {
                "start_time": datetime.now().isoformat()
            }
        cycle_meta["total_small_cycles"] += 1
        self.session_metadata["total_small_cycles"] += 1
        self._save_session_metadata()
        
        return small_cycle_dir
    
    def log_screenshots(
        self,
        screenshot: str | None = None,
        annotated_screenshot: str | None = None,
        action_name: str = "screenshot",
        metadata: dict[str, Any] | None = None
    ) -> Path:
        """Save screenshots with proper naming in current context."""
        # Determine the correct directory based on context
        if self.current_small_cycle > 0:
            # We're in an execute node with small cycles
            log_dir = (
                self.session_dir / 
                f"big_cycle_{self.current_big_cycle:02d}" /
                f"node_step_{self.current_node_step:03d}_2_execute" /
                f"small_cycle_{self.current_small_cycle:02d}"
            )
        else:
            # We're in a non-execute node
            node_name = "plan" if self.current_node_step == 1 else "replan"
            node_folder = self.node_type_mapping.get(node_name, f"x_{node_name}")
            log_dir = (
                self.session_dir / 
                f"big_cycle_{self.current_big_cycle:02d}" /
                f"node_step_{self.current_node_step:03d}_{node_folder}"
            )
        
        log_dir.mkdir(parents=True, exist_ok=True)
        
        # Create unique filename with timestamp
        timestamp = datetime.now().strftime("%H%M%S_%f")[:-3]  # HHMMSS_mmm
        
        # Save screenshots
        if screenshot:
            self._save_screenshot(
                screenshot, 
                log_dir / f"{timestamp}_{action_name}_original.png"
            )
        
        if annotated_screenshot:
            self._save_screenshot(
                annotated_screenshot,
                log_dir / f"{timestamp}_{action_name}_annotated.png"
            )
        
        # Save metadata if provided
        if metadata:
            metadata_file = log_dir / f"{timestamp}_{action_name}_metadata.json"
            with open(metadata_file, "w", encoding="utf-8") as f:
                json.dump(metadata, f, indent=2, ensure_ascii=False)
        
        return log_dir
    
    def log_action(
        self,
        action_type: str,
        data: dict[str, Any],
        screenshot: str | None = None,
        annotated_screenshot: str | None = None,
        parsed_elements: list[dict[str, Any]] | None = None
    ):
        """Log an action with associated data and screenshots."""
        # Save screenshots
        log_dir = self.log_screenshots(
            screenshot=screenshot,
            annotated_screenshot=annotated_screenshot,
            action_name=action_type,
            metadata={
                "action_type": action_type,
                "data": data,
                "timestamp": datetime.now().isoformat(),
                "parsed_elements_count": len(parsed_elements) if parsed_elements else 0
            }
        )
        
        # Save parsed elements if provided
        if parsed_elements:
            timestamp = datetime.now().strftime("%H%M%S_%f")[:-3]
            elements_file = log_dir / f"{timestamp}_{action_type}_elements.json"
            with open(elements_file, "w", encoding="utf-8") as f:
                json.dump(parsed_elements, f, indent=2, ensure_ascii=False)
    
    def log_llm_interaction(
        self,
        request_messages: list[Any],
        response: Any,
        model_name: str = "unknown",
        metadata: dict[str, Any] | None = None
    ):
        """Log LLM request and response."""
        # Determine the correct directory based on context
        if self.current_small_cycle > 0:
            # We're in an execute node with small cycles
            log_dir = (
                self.session_dir / 
                f"big_cycle_{self.current_big_cycle:02d}" /
                f"node_step_{self.current_node_step:03d}_2_execute" /
                f"small_cycle_{self.current_small_cycle:02d}"
            )
        else:
            # We're in a non-execute node
            cycle_dir = self.session_dir / f"big_cycle_{self.current_big_cycle:02d}"
            # Find the current node directory
            for d in cycle_dir.iterdir():
                if d.is_dir() and d.name.startswith(f"node_step_{self.current_node_step:03d}_"):
                    log_dir = d
                    break
            else:
                # Fallback if directory not found
                log_dir = cycle_dir
        
        log_dir.mkdir(parents=True, exist_ok=True)
        
        # Create unique filename with timestamp
        timestamp = datetime.now().strftime("%H%M%S_%f")[:-3]
        
        # Prepare request data
        request_data = {
            "model": model_name,
            "timestamp": datetime.now().isoformat(),
            "messages": []
        }
        
        # Convert messages to serializable format
        for msg in request_messages:
            if hasattr(msg, 'content') and hasattr(msg, 'type'):
                # It's a LangChain message
                msg_dict = {
                    "type": msg.type,
                    "content": msg.content
                }
                if hasattr(msg, 'name'):
                    msg_dict["name"] = msg.name
                if hasattr(msg, 'tool_calls'):
                    msg_dict["tool_calls"] = msg.tool_calls
                request_data["messages"].append(msg_dict)
            else:
                # It's already a dict or other format
                request_data["messages"].append(str(msg))
        
        # Save LLM request
        request_file = log_dir / f"{timestamp}_llm_request.json"
        with open(request_file, "w", encoding="utf-8") as f:
            json.dump(request_data, f, indent=2, ensure_ascii=False)
        
        # Prepare response data
        response_data = {
            "timestamp": datetime.now().isoformat(),
            "content": None,
            "tool_calls": None,
            "metadata": metadata or {}
        }
        
        # Extract response content
        if hasattr(response, 'content'):
            response_data["content"] = response.content
        if hasattr(response, 'tool_calls') and response.tool_calls:
            response_data["tool_calls"] = [
                {
                    "name": tc.get("name", "unknown"),
                    "args": tc.get("args", {}),
                    "id": tc.get("id", "")
                } for tc in response.tool_calls
            ]
        
        # Save LLM response
        response_file = log_dir / f"{timestamp}_llm_response.json"
        with open(response_file, "w", encoding="utf-8") as f:
            json.dump(response_data, f, indent=2, ensure_ascii=False)
    
    def finalize_session(self, task_completed: bool):
        """Finalize the session."""
        self.session_metadata["end_time"] = datetime.now().isoformat()
        self.session_metadata["task_completed"] = task_completed
        self._save_session_metadata()
        
        # Generate session report
        self._generate_session_report()
    
    def _generate_session_report(self):
        """Generate a markdown report of the session."""
        report_lines = [
            "# Agent Session Report",
            "",
            f"**Session ID:** {self.session_id}",
            f"**Start Time:** {self.session_metadata['start_time']}",
            f"**End Time:** {self.session_metadata.get('end_time', 'N/A')}",
            f"**Task Status:** {'✅ Completed' if self.session_metadata['task_completed'] else '❌ Not Completed'}",
            "",
            "## Summary",
            f"- **Big Cycles:** {self.session_metadata['total_big_cycles']}",
            f"- **Node Steps:** {self.session_metadata['total_node_steps']}",
            f"- **Small Cycles (ReAct):** {self.session_metadata['total_small_cycles']}",
            "",
            "## Execution Details",
            ""
        ]
        
        # Add details for each big cycle
        for cycle_num, cycle_data in self.session_metadata["big_cycles"].items():
            report_lines.append(f"### Big Cycle {cycle_num}")
            report_lines.append(f"- **Node Steps:** {cycle_data['total_node_steps']}")
            report_lines.append(f"- **Small Cycles:** {cycle_data['total_small_cycles']}")
            report_lines.append("")
            
            # Add node step details
            for step_num, step_data in cycle_data["node_steps"].items():
                node_name = step_data["node_name"]
                report_lines.append(f"#### Node Step {step_num}: {node_name.upper()}")
                
                if step_data["small_cycles"]:
                    report_lines.append(f"- **Small Cycles:** {len(step_data['small_cycles'])}")
                
                # Link to directory
                node_folder = self.node_type_mapping.get(node_name, f"x_{node_name}")
                rel_path = f"big_cycle_{int(cycle_num):02d}/node_step_{int(step_num):03d}_{node_folder}"
                report_lines.append(f"- **Directory:** [{rel_path}]({rel_path})")
                report_lines.append("")
        
        # Save report
        report_file = self.session_dir / "session_report.md"
        with open(report_file, "w", encoding="utf-8") as f:
            f.write("\n".join(report_lines))
        
        return report_file


# Global logger instance
_hierarchical_logger: HierarchicalLogger | None = None


def initialize_hierarchical_logger(session_id: str, log_dir: str = "agent_logs_planexecute") -> HierarchicalLogger:
    """Initialize the hierarchical logger."""
    global _hierarchical_logger
    _hierarchical_logger = HierarchicalLogger(session_id, log_dir)
    return _hierarchical_logger


def get_hierarchical_logger() -> HierarchicalLogger | None:
    """Get the current hierarchical logger instance."""
    return _hierarchical_logger