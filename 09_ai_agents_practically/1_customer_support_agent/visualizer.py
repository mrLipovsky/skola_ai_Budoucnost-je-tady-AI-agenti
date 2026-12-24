import io

from PIL import Image


def visualize(graph, output_file_name):
    """Render a compiled graph to PNG. Optional - failures are ignored."""
    try:
        png = graph.get_graph().draw_mermaid_png()
        Image.open(io.BytesIO(png)).save(output_file_name, "PNG")
    except Exception:
        # Needs network access to the mermaid renderer; never worth failing a run over.
        pass
