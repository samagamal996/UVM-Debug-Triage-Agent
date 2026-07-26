# 🚀 [Tips Hindawi](https://www.tipshindawi.com/) Challenge (June–July) 2026

> 🏆 This repository is my official submission for the [ **Tips Hindawi** ](https://www.tipshindawi.com/) **Challenge (June–July) 2026**.

## 👤 Participant

| Field            | Value                                |
| ---------------- | ------------------------------------ |
| Full Name        | Sama [Your Last Name]                |
| Project Name     | UVM Debug Triage Agent               |
| GitHub Username  | samagamal996                         |
| Challenge Batch  | June–July 2026                       |
| Training Program | Large Language Models (LLMs) Program |
| Organization     | [**Edrak for Ai**](https://edrak4ai.com/en)                         |

---

# 📖 Project Overview

**UVM Debug Triage Agent** is an AI-powered assistant that automates one of the most time-consuming tasks in chip verification: correlating dozens of failing UVM simulation assertions/errors back to a single root cause.

When a regression run fails, a verification engineer typically has to manually read through hundreds of `UVM_ERROR`/`UVM_FATAL` log lines, trace which failure happened first, walk up the testbench hierarchy to find where a bad value originated, and figure out which failures are just downstream symptoms of one earlier bug — instead of ten separate bugs.

This project uses an **AI agent** that reasons over a parsed UVM log, retrieves relevant module/spec context via **RAG**, clusters cascading failures under one likely root cause, and returns a clean, structured triage report (via **Pydantic output parsing**) instead of a wall of raw log text. A grounded Q&A chat layer lets the user ask follow-up questions about the generated report.

---

# ✨ Features

* **Automated log parsing** — extracts structured failure records (timestamp, severity, component hierarchy path, message) from raw UVM simulation logs.
* **RAG-grounded root-cause reasoning** — retrieves relevant module/spec descriptions so the agent's explanations are grounded in the actual design intent, not guesses from assertion names alone.
* **Agentic failure clustering** — the agent dynamically decides which tools to call (sort by time, check shared hierarchy ancestry, retrieve spec context) to group cascading failures into a single root-cause hypothesis, rather than following a fixed pipeline.
* **Structured, audit-ready output** — every root-cause cluster is returned as a validated Pydantic schema (root cause, confidence, evidence, suggested fix location) instead of free-form text.
* **Interactive follow-up Q&A** — a grounded chat layer lets the user ask "why was this flagged?" or "what about failure X?" directly against the generated report.
* **Streamlit interface** — upload/paste a log, view the parsed failures, watch the agent's reasoning trace, and read the final triage report, all in one UI.

---

# 🛠️ Technologies Used

* **Python**
* **Anthropic Claude API** — agent reasoning & tool-calling, Q&A layer
* **ChromaDB** — local vector store for RAG over spec/module documentation
* **Pydantic** — structured input/output validation
* **Streamlit** — front-end UI
* **Regex-based log parsing** (Python `re`)

---

# ⚙️ Installation

```bash
git clone https://github.com/samagamal996/UVM-Debug-Triage-Agent.git
cd UVM-Debug-Triage-Agent
pip install -r requirements.txt
```

Add your Anthropic API key to a `.env` file:

```
ANTHROPIC_API_KEY=your_key_here
```

---

# 🚀 Usage

```bash
streamlit run app.py
```

1. Upload or paste a UVM simulation log (a sample synthetic log with a known injected bug is provided in `data/synthetic_log.txt`).
2. Click **Run Triage** to parse the log and let the agent investigate.
3. Review the structured root-cause report and the agent's tool-call reasoning trace.
4. Use the chat box below the report to ask follow-up questions about the findings.

---

# 📸 Demo

*(Add screenshots, GIFs, or a demo video here.)*

---

# 📈 Results

* Successfully clusters cascading UVM assertion failures into a single root-cause hypothesis on the provided synthetic regression log.
* Correctly localizes the injected bug (FIFO write-pointer overflow) as the root cause of multiple downstream failures.
* Produces structured, schema-validated triage reports suitable for direct use by a verification engineer.

---

# 🔮 Future Improvements

* Support ingestion of real waveform data (VCD/FSDB) for deeper signal-level root-cause analysis.
* Live integration with simulator regression pipelines instead of static log upload.
* Extend the agent's Q&A layer to re-trigger tool calls for questions requiring new retrieval (fully agentic follow-up, beyond the current grounded-only chat).
* Fine-tune a small model on verification-specific language for more natural root-cause explanations.

---

# 📚 About the Challenge

This project was developed as part of the [**Tips Hindawi**](https://www.tipshindawi.com/) **Challenge (June–July) 2026**.

[Tips Hindawi](https://www.tipshindawi.com/) is the internships department of [**Edrak for Ai**](https://edrak4ai.com/en), and the challenge encourages participants to build real-world projects, apply practical skills, and showcase their work through GitHub.

For more information about the challenge, training programs, and upcoming batches, visit the official [Tips Hindawi](https://www.tipshindawi.com/) website.

---

# 📄 License

This project is shared for educational and portfolio purposes.
