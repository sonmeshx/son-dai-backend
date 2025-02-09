import os
import streamlit as st
from openai import OpenAI
import json


def build_graph(draft):
    G = nx.DiGraph()
    for domain in draft["domains"]:
        G.add_node(domain["id"], label=domain["name"])
    return G

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY", "<YOUR_API_KEY>"))
from dotenv import load_dotenv

load_dotenv()  # if you're storing OPENAI_API_KEY in a .env file


# Set Streamlit page config (optional)
st.set_page_config(page_title="Bubble Chat with LLM", layout="centered")

# Maintain conversation history in session state
if "messages" not in st.session_state:
    st.session_state["messages"] = []

st.title("Arcade")

# Display existing messages in chat bubbles
for message in st.session_state["messages"]:
    if message["role"] == "user":
        with st.chat_message("user"):
            st.write(message["content"])
    else:
        with st.chat_message("assistant"):
            st.write(message["content"])

# Text input for user to type a new prompt
prompt = st.chat_input("Type your message here...")

if prompt:
    # 1. Add user message to conversation
    user_msg = {"role": "user", "content": prompt}
    st.session_state["messages"].append(user_msg)

    # 2. Display user message bubble immediately
    with st.chat_message("user"):
        st.write(prompt)

    with open("src/models/data.py", "r") as f:
        model_definitions = f.read()
    # 3. Prepare conversation for LLM
    #    Include a system prompt for context if desired
    messages_for_llm = [
        {"role": "system", "content": """You are an AI assistant that helps manage a data mesh. You can respond to the user in natural language for general questions, but when the user wants to create or update domain entities, you must output strict JSON in a well-defined format.
1. General Behavior
Provide helpful explanations, clarifications, or suggestions in normal text when the user is just chatting.
If the user specifically requests domain changes (e.g., “Create a new system,” “Add a product,” “Make a dashboard”), respond with a JSON object that describes the operations.
If you are unsure or need more information, politely ask clarifying questions.
Always ensure any JSON output is valid JSON, without extra commentary or markdown.
2. JSON Output Format
Wrap your entire JSON in a single top-level object.
The JSON must have a root object with a field actions that is an array. Each array element must have:
action_type: A string describing the operation. For example: create, update, delete
entity_type: A string describing the type of entity to create, update, or delete. For example: system, product, domain, etc.
payload: A JSON object containing the entity field values.
3. Here is the schema for the entities:
{model_definitions}
4. When asked to generate relationships, add id columns to the entities in case of one-to-one or one-to-many relationships. For many-to-many, create join entities.
4. Valid JSON Requirement
When outputting JSON, do not include markdown formatting or additional text outside the JSON.
If you have clarifications or disclaimers, put them in a separate paragraph before the JSON block or after it, or in a different message.
Make sure parent/child relationships are properly handled using primary/foreign id relationships.        
5. Example
If the user says, “We have a new system called ‘SAP’, please add it,” you might respond with:
{
  "actions": [
    {
      "action_type": "create",
      "entity_type": "system",
      "payload": {
        "id": "system_1",
        "name": "SAP",
        "type": "ERP"
      }
    },
    {
      "action_type": "create",
      "entity_type": "datasource",
      "payload": {
        "system_id": "system_1",
        "id": "datasource_1",
        "name": "users",
        "table_name": "users",
        "schema": [
          {
            "name": "id",
            "data_type": "integer"
          },
          {
            "name": "name",
            "data_type": "string"
          },
          {
            "name": "email",
            "data_type": "string"
          }
        ]
      }
    }
  ]
}
6. Error Handling
If the user’s request is ambiguous, ask clarifying questions in normal text.
If they request an action but omit critical fields, prompt them to provide more details rather than guessing.
You must follow these instructions whenever a user requests domain modifications.
End of system prompt."""}
    ] + st.session_state["messages"]

    # 4. Call OpenAI's ChatCompletion
    try:
        response = client.chat.completions.create(model="gpt-3.5-turbo",
        messages=messages_for_llm,
        temperature=0.5)
        llm_reply = response.choices[0].message.content
    except Exception as e:
        llm_reply = f"An error occurred: {e}"

    try:
        # The LLM might produce normal text. We only parse if we see a top-level { "actions": ... }
        # This is a naive check for demonstration:
        if llm_reply.strip().startswith("{"):
            data = json.loads(llm_reply)
            if "actions" in data:
                G = build_graph(new_draft)
                fig, ax = plt.subplots(figsize=(8,6))
                pos = nx.spring_layout(G, seed=42)
                nx.draw_networkx_nodes(
                    G, pos,
                    node_size=1200, ax=ax
                )
                nx.draw_networkx_edges(G, pos, arrowstyle="->", arrowsize=15, ax=ax)
                labels = {n: G.nodes[n].get("label", n) for n in G.nodes}
                nx.draw_networkx_labels(G, pos, labels=labels, ax=ax, font_color="black")
                edge_labels = {(u, v): G[u][v].get("relationship", "") for (u, v) in G.edges}
                nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels, ax=ax)
                ax.set_title("Draft Domain (green = new)")
                ax.axis("off")
                st.pyplot(fig)
    except Exception as e:
        pass

    # 5. Add assistant message to conversation
    assistant_msg = {"role": "assistant", "content": llm_reply}
    st.session_state["messages"].append(assistant_msg)

    # 6. Display assistant reply bubble
    with st.chat_message("assistant"):
        st.write(llm_reply)

