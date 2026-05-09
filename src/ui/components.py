import gradio as gr

def create_chat_panel():
    with gr.Column():
        gr.Markdown("### Command Chat")
        chatbot = gr.Chatbot(height=300)
        msg = gr.Textbox(placeholder="Enter command...", label="Input")
        clear = gr.Button("Clear Chat")
    return chatbot, msg, clear

def create_threat_list():
    with gr.Column():
        gr.Markdown("### Active Threats")
        threat_table = gr.Dataframe(
            headers=["ID", "Class", "Distance", "Speed", "Status"],
            datatype=["str", "str", "number", "number", "str"],
            row_count=5,
            col_count=(5, "fixed")
        )
    return threat_table

def create_agent_feed():
    with gr.Column():
        gr.Markdown("### Agent Activity Feed")
        feed = gr.Textbox(lines=10, max_lines=15, label="Live Logs", interactive=False)
    return feed
