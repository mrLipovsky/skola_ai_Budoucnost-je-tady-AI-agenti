"""
Comprehensive logging system for agent execution steps.

This module provides functionality to log each step of the agent's execution,
including screenshots, parsed elements, and action details.
"""

import os
import json
import base64
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List
import shutil


class StepLogger:
    """Logger for agent execution steps with screenshot and data persistence."""
    
    def __init__(self, session_id: Optional[str] = None, log_dir: str = "agent_logs"):
        """Initialize the step logger.
        
        Args:
            session_id: Unique session identifier. If None, generates timestamp-based ID
            log_dir: Base directory for logs
        """
        # Generate session ID if not provided
        if session_id is None:
            session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        self.session_id = session_id
        self.log_dir = Path(log_dir)
        self.session_dir = self.log_dir / session_id
        
        # Create directory structure
        self._setup_directories()
        
        # Step counter
        self.step_counter = 0
        
        # Session metadata
        self.session_metadata = {
            "session_id": session_id,
            "start_time": datetime.now().isoformat(),
            "steps": []
        }
        
        print(f"📝 Step logger initialized - Session: {session_id}")
        print(f"📁 Logging to: {self.session_dir}")
    
    def _setup_directories(self):
        """Create directory structure for logging."""
        directories = [
            self.session_dir,
            self.session_dir / "steps"
        ]
        
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)
    
    def log_step(self, 
                 step_type: str,
                 node_name: str,
                 data: Dict[str, Any],
                 screenshot: Optional[str] = None,
                 annotated_screenshot: Optional[str] = None,
                 parsed_elements: Optional[List[Dict[str, Any]]] = None,
                 metadata: Optional[Dict[str, Any]] = None) -> str:
        """Log a single step of agent execution.
        
        Args:
            step_type: Type of step (e.g., "vision", "action", "routing")
            node_name: Name of the node executing the step
            data: Step data to log
            screenshot: Base64 encoded screenshot
            annotated_screenshot: Base64 encoded annotated screenshot
            parsed_elements: List of parsed UI elements
            metadata: Additional metadata
            
        Returns:
            Step ID for reference
        """
        self.step_counter += 1
        step_id = f"step_{self.step_counter:04d}"
        timestamp = datetime.now().isoformat()
        
        # Create step directory
        step_dir = self.session_dir / "steps" / step_id
        step_dir.mkdir(exist_ok=True)
        
        # Save screenshots if provided
        if screenshot:
            self._save_screenshot(screenshot, step_dir / "screenshot_original.png")
        
        if annotated_screenshot:
            self._save_screenshot(annotated_screenshot, step_dir / "screenshot_annotated.png")
        
        # Save parsed elements if provided
        if parsed_elements:
            parsed_file = step_dir / "parsed_elements.json"
            with open(parsed_file, 'w', encoding='utf-8') as f:
                json.dump(parsed_elements, f, indent=2, ensure_ascii=False)
        
        # Create step summary
        step_summary = {
            "step_id": step_id,
            "step_number": self.step_counter,
            "timestamp": timestamp,
            "step_type": step_type,
            "node_name": node_name,
            "data": data,
            "metadata": metadata or {},
            "has_screenshot": screenshot is not None,
            "has_annotated_screenshot": annotated_screenshot is not None,
            "parsed_elements_count": len(parsed_elements) if parsed_elements else 0
        }
        
        # Save step summary
        summary_file = step_dir / "step_summary.json"
        with open(summary_file, 'w', encoding='utf-8') as f:
            json.dump(step_summary, f, indent=2, ensure_ascii=False)
        
        # Update session metadata
        self.session_metadata["steps"].append(step_summary)
        self.session_metadata["last_updated"] = timestamp
        self.session_metadata["total_steps"] = self.step_counter
        
        # Save updated session metadata
        self._save_session_metadata()
        
        # Log to console (simplified - no redundant step numbers)
        if parsed_elements:
            print(f"   📊 Parsed {len(parsed_elements)} UI elements")
        if screenshot and annotated_screenshot:
            print(f"   📸 Screenshots saved")
        
        return step_id
    
    def log_routing_decision(self, from_node: str, to_node: str, reason: str, state_summary: Dict[str, Any]):
        """Log a routing decision."""
        self.log_step(
            step_type="routing",
            node_name="supervisor",
            data={
                "from_node": from_node,
                "to_node": to_node,
                "reason": reason,
                "state_summary": state_summary
            }
        )
    
    def log_action(self, action_name: str, action_args: Dict[str, Any], result: Any, screenshot_before: Optional[str] = None):
        """Log an action execution."""
        self.log_step(
            step_type="action",
            node_name="action_executor",
            data={
                "action_name": action_name,
                "action_args": action_args,
                "result": str(result)
            },
            screenshot=screenshot_before,
            metadata={"action_type": action_name}
        )
    
    def log_vision_analysis(self, screenshot: str, annotated_screenshot: Optional[str], parsed_elements: List[Dict[str, Any]], analysis_time: float):
        """Log vision analysis results."""
        self.log_step(
            step_type="vision",
            node_name="vision_analyzer",
            data={
                "analysis_time": analysis_time,
                "elements_found": len(parsed_elements),
                "element_types": list(set(e.get("type", "unknown") for e in parsed_elements))
            },
            screenshot=screenshot,
            annotated_screenshot=annotated_screenshot,
            parsed_elements=parsed_elements
        )
    
    def log_error(self, node_name: str, error_message: str, error_details: Dict[str, Any]):
        """Log an error occurrence."""
        self.log_step(
            step_type="error",
            node_name=node_name,
            data={
                "error_message": error_message,
                "error_details": error_details
            },
            metadata={"severity": "error"}
        )
    
    def _save_screenshot(self, base64_data: str, filepath: Path):
        """Save a base64 encoded screenshot to file.
        
        Args:
            base64_data: Base64 encoded image data
            filepath: Path to save the image
        """
        try:
            # Decode base64
            image_data = base64.b64decode(base64_data)
            
            # Save to file
            with open(filepath, 'wb') as f:
                f.write(image_data)
        except Exception as e:
            print(f"⚠️ Failed to save screenshot to {filepath}: {e}")
    
    def _save_session_metadata(self):
        """Save session metadata to file."""
        metadata_file = self.session_dir / "session_metadata.json"
        with open(metadata_file, 'w', encoding='utf-8') as f:
            json.dump(self.session_metadata, f, indent=2, ensure_ascii=False)
    
    def generate_session_report(self) -> str:
        """Generate a summary report for the session.
        
        Returns:
            Path to the generated report
        """
        report_file = self.session_dir / "session_report.md"
        
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(f"# Agent Session Report\n\n")
            f.write(f"**Session ID:** {self.session_id}\n")
            f.write(f"**Start Time:** {self.session_metadata['start_time']}\n")
            f.write(f"**Total Steps:** {self.step_counter}\n\n")
            
            f.write("## Step Summary\n\n")
            
            for step in self.session_metadata["steps"]:
                f.write(f"### Step {step['step_number']}: {step['step_type'].title()}\n")
                f.write(f"- **Node:** {step['node_name']}\n")
                f.write(f"- **Timestamp:** {step['timestamp']}\n")
                
                if step['has_screenshot']:
                    f.write(f"- **Screenshots:** ")
                    if step['has_screenshot']:
                        f.write(f"[Original](steps/{step['step_id']}/screenshot_original.png) ")
                    if step['has_annotated_screenshot']:
                        f.write(f"[Annotated](steps/{step['step_id']}/screenshot_annotated.png)")
                    f.write("\n")
                
                if step['parsed_elements_count'] > 0:
                    f.write(f"- **Parsed Elements:** {step['parsed_elements_count']} "
                           f"([View JSON](steps/{step['step_id']}/parsed_elements.json))\n")
                
                f.write("\n")
        
        print(f"📄 Session report generated: {report_file}")
        return str(report_file)
    
    def get_session_directory(self) -> Path:
        """Get the session directory path."""
        return self.session_dir
    
    def get_current_step_number(self) -> int:
        """Get the current step number."""
        return self.step_counter


# Global logger instance
_step_logger: Optional[StepLogger] = None


def get_step_logger() -> Optional[StepLogger]:
    """Get the global step logger instance."""
    return _step_logger


def initialize_step_logger(session_id: Optional[str] = None, log_dir: str = "agent_logs") -> StepLogger:
    """Initialize the global step logger.
    
    Args:
        session_id: Session ID
        log_dir: Log directory
        
    Returns:
        Initialized StepLogger instance
    """
    global _step_logger
    _step_logger = StepLogger(session_id, log_dir)
    return _step_logger


def log_step(*args, **kwargs):
    """Convenience function to log a step using the global logger."""
    logger = get_step_logger()
    if logger:
        return logger.log_step(*args, **kwargs)
    else:
        print("⚠️ Step logger not initialized")


# Convenience functions for specific logging types
def log_tool_execution(
    tool_name: str,
    tool_args: Dict[str, Any],
    result: Any,
    screenshot: Optional[str] = None,
):
    """Log tool execution."""
    logger = get_step_logger()
    if logger:
        logger.log_step(
            step_type="tool_execution",
            node_name="tools",
            data={"tool": tool_name, "args": tool_args, "result": result},
            screenshot=screenshot,
            metadata={"tool_name": tool_name},
        )


def log_agent_reasoning(messages: List[Any], has_tool_calls: bool, iteration: int, llm_request: Optional[List[Any]] = None, llm_response: Optional[Any] = None):
    """Log agent reasoning step with LLM request and response.
    
    Args:
        messages: Messages sent to/from the agent
        has_tool_calls: Whether the response contains tool calls
        iteration: Current iteration number
        llm_request: Complete list of messages sent to the LLM
        llm_response: Raw response from the LLM
    """
    logger = get_step_logger()
    if logger:
        # Extract last message content
        last_message = messages[-1] if messages else None
        content = ""
        tool_calls = []

        if last_message:
            if hasattr(last_message, "content"):
                content = str(last_message.content)[:500]
            if hasattr(last_message, "tool_calls"):
                tool_calls = [tc["name"] for tc in last_message.tool_calls]

        # Prepare LLM request data
        llm_request_data = []
        if llm_request:
            for msg in llm_request:
                msg_data = {
                    "type": type(msg).__name__,
                    "content": None
                }
                if hasattr(msg, "content"):
                    # Handle both string content and list content (for multimodal)
                    if isinstance(msg.content, str):
                        msg_data["content"] = msg.content
                    elif isinstance(msg.content, list):
                        # For multimodal messages, extract text parts
                        text_parts = [part.get("text", "") for part in msg.content if part.get("type") == "text"]
                        msg_data["content"] = " ".join(text_parts)
                        msg_data["has_image"] = any(part.get("type") == "image_url" for part in msg.content)
                llm_request_data.append(msg_data)

        # Prepare LLM response data
        llm_response_data = None
        if llm_response:
            llm_response_data = {
                "type": type(llm_response).__name__,
                "content": str(llm_response.content) if hasattr(llm_response, "content") else None,
                "tool_calls": []
            }
            if hasattr(llm_response, "tool_calls") and llm_response.tool_calls:
                llm_response_data["tool_calls"] = [
                    {
                        "name": tc["name"],
                        "args": tc["args"]
                    } for tc in llm_response.tool_calls
                ]

        step_id = logger.log_step(
            step_type="agent_reasoning",
            node_name="agent",
            data={
                "iteration": iteration,
                "has_tool_calls": has_tool_calls,
                "tool_calls": tool_calls,
                "reasoning": content,
                "llm_request": llm_request_data,
                "llm_response": llm_response_data,
            },
            metadata={"iteration": iteration},
        )
        
        # Also save full LLM request/response to separate files for detailed inspection
        if llm_request or llm_response:
            step_dir = logger.session_dir / "steps" / step_id
            
            if llm_request:
                llm_request_file = step_dir / "llm_request.json"
                with open(llm_request_file, 'w', encoding='utf-8') as f:
                    # Convert messages to serializable format
                    request_data = []
                    for msg in llm_request:
                        msg_dict = {
                            "type": type(msg).__name__,
                            "content": msg.content if hasattr(msg, "content") else None
                        }
                        if hasattr(msg, "additional_kwargs"):
                            msg_dict["additional_kwargs"] = msg.additional_kwargs
                        request_data.append(msg_dict)
                    json.dump(request_data, f, indent=2, ensure_ascii=False)
                    
            if llm_response:
                llm_response_file = step_dir / "llm_response.json"
                with open(llm_response_file, 'w', encoding='utf-8') as f:
                    response_dict = {
                        "type": type(llm_response).__name__,
                        "content": llm_response.content if hasattr(llm_response, "content") else None
                    }
                    if hasattr(llm_response, "tool_calls") and llm_response.tool_calls:
                        response_dict["tool_calls"] = llm_response.tool_calls
                    if hasattr(llm_response, "additional_kwargs"):
                        response_dict["additional_kwargs"] = llm_response.additional_kwargs
                    json.dump(response_dict, f, indent=2, ensure_ascii=False)


def log_screen_analysis(
    screenshot: str, parsed_elements: List[Dict[str, Any]], element_count: int, annotated_screenshot: Optional[str] = None
):
    """Log screen analysis results."""
    logger = get_step_logger()
    if logger:
        logger.log_vision_analysis(
            screenshot=screenshot,
            annotated_screenshot=annotated_screenshot,
            parsed_elements=parsed_elements,
            analysis_time=0,  # We don't track time in simplified version
        )


def get_current_step_number() -> int:
    """Get the current step number from the global logger."""
    logger = get_step_logger()
    if logger:
        return logger.get_current_step_number()
    return 0