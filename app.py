import os

os.environ.setdefault("GRADIO_SERVER_PORT", "7861")

import uvicorn

from app.main import app

try:
    import gradio as gr
    import spaces

    @spaces.GPU
    def _gpu_probe():
        return "ok"

    with gr.Blocks() as demo:
        gr.Markdown("ReturnGuard GPU probe")
        output = gr.Textbox(label="Status")
        button = gr.Button("Check")
        button.click(fn=_gpu_probe, outputs=output)

    app = gr.mount_gradio_app(app, demo, path="/gradio")

except Exception:
    pass

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "7860")))
