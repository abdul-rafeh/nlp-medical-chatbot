# 1. MAC STABILIZERS MUST BE THE ABSOLUTE FIRST LINES
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OBJC_DISABLE_INITIALIZE_FORK_SAFETY"] = "YES"

# 2. NOW IMPORT THE REST
import json
import pickle
import faiss
import numpy as np
import torch
import time
from datetime import datetime
from collections import defaultdict
from contextlib import asynccontextmanager
import asyncio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.responses import StreamingResponse, HTMLResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Literal
from chat_features import citations_for, rewrite_followup, suggested_questions, numbered_context
from transformers import pipeline
from sentence_transformers import SentenceTransformer
from openai import OpenAI
from rank_bm25 import BM25Okapi

# Lock down PyTorch threads for local CPU stability
torch.set_num_threads(1)

# --- GLOBAL VARIABLES ---
model_a = None
model_b = None
embedder = None
indices = {}
texts = {}
bm25_indices = {}
llm_client = None

# --- STARTUP: LIFESPAN MANAGER ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    global model_a, model_b, embedder, indices, texts, bm25_indices, llm_client
    print("\n" + "="*60)
    print("🚀 INITIALIZING MEDIASSIST: FULL RAG PIPELINE")
    print("="*60)

    # 1. Initialize LLM Client
    print("⚖️ Initializing LLM API Client...")
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        raise RuntimeError("Set OPENAI_API_KEY before starting MediAssist.")
    llm_client = OpenAI()

    # 2. Load YOUR Custom Bio-ClinicalBERT Routers
    print("🧠 Loading Model A (Gatekeeper)...")
    model_a = pipeline("text-classification", model="./Model_A_Router", device=-1)

    print("🧠 Loading Model B (Specialist)...")
    model_b = pipeline("text-classification", model="./Model_B_Specialist_V4", device=-1)

    # 3. Load Vectorizer & Indices
    print("📐 Loading Sentence Embedder...")
    embedder = SentenceTransformer('all-MiniLM-L6-v2', device='cpu')

    def load_index(name, path_prefix):
        index_path = f"{path_prefix}.index"
        text_path = f"{path_prefix}_texts.json"
        bm25_path = f"{path_prefix}_bm25.pkl"

        if os.path.exists(index_path) and os.path.exists(text_path):
            indices[name] = faiss.read_index(index_path)
            with open(text_path, "r") as f:
                texts[name] = json.load(f)

            # Load BM25 index if available
            bm25_status = "no BM25"
            if os.path.exists(bm25_path):
                with open(bm25_path, "rb") as f:
                    bm25_indices[name] = pickle.load(f)
                bm25_status = "BM25 ✓"

            print(f"  ✅ {name.upper():<10} | {indices[name].ntotal:>7} records | {bm25_status}")
        else:
            print(f"  ⚠️  {name.upper():<10} | NOT FOUND at {path_prefix}")

    load_index("semantic", "indices/healthcare_full")
    load_index("drug", "indices/drug_authority")
    load_index("condition", "indices/condition_authority")
    load_index("pubmed", "indices/pubmed_qa") # Updated to match your screenshot

    print("\n✨ SYSTEM READY! Listening on http://0.0.0.0:8000")
    print("   Dashboard: http://127.0.0.1:8000/dashboard")
    print("   Live pipeline WebSocket: ws://127.0.0.1:8000/ws/dashboard\n")
    yield

app = FastAPI(title="MediAssist Production RAG", lifespan=lifespan)

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=204)

# Add CORS middleware for dashboard
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- ANALYTICS TRACKING ---
analytics = {
    "total_queries": 0,
    "successful_queries": 0,
    "rejected_queries": 0,
    "emergency_queries": 0,
    "intents": defaultdict(int),
    "databases": defaultdict(int),
    "entity_types": defaultdict(int),
    "avg_response_time_ms": 0,
    "response_times": [],
    "queries_per_hour": defaultdict(int),
    "recent_queries": [],
}

# Pipeline step tracking for real-time visualization
pipeline_events = []

# WebSocket connections for live dashboard
dashboard_connections: list[WebSocket] = []

async def broadcast_to_dashboard(message: dict):
    """Broadcast a message to all connected dashboard clients."""
    if not dashboard_connections:
        return
    message_json = json.dumps(message)
    disconnected = []
    for ws in dashboard_connections:
        try:
            await ws.send_text(message_json)
        except:
            disconnected.append(ws)
    for ws in disconnected:
        if ws in dashboard_connections:
            dashboard_connections.remove(ws)

def track_analytics(data: dict):
    """Track analytics for a completed query."""
    analytics["total_queries"] += 1

    if data.get("status") == "success":
        analytics["successful_queries"] += 1
    elif data.get("status") == "rejected":
        analytics["rejected_queries"] += 1
    elif data.get("status") == "emergency":
        analytics["emergency_queries"] += 1

    if data.get("intent"):
        analytics["intents"][data["intent"]] += 1
    if data.get("database"):
        analytics["databases"][data["database"]] += 1
    if data.get("entity_type"):
        analytics["entity_types"][data["entity_type"]] += 1

    if data.get("response_time_ms"):
        analytics["response_times"].append(data["response_time_ms"])
        if len(analytics["response_times"]) > 100:
            analytics["response_times"] = analytics["response_times"][-100:]
        analytics["avg_response_time_ms"] = sum(analytics["response_times"]) / len(analytics["response_times"])

    hour_key = datetime.now().strftime("%Y-%m-%d %H:00")
    analytics["queries_per_hour"][hour_key] += 1

    analytics["recent_queries"].append({
        "query": data.get("query", "")[:100],
        "status": data.get("status"),
        "intent": data.get("intent"),
        "database": data.get("database"),
        "timestamp": datetime.now().isoformat(),
        "response_time_ms": data.get("response_time_ms", 0)
    })
    if len(analytics["recent_queries"]) > 50:
        analytics["recent_queries"] = analytics["recent_queries"][-50:]

def create_pipeline_event(query_id: str, query: str):
    """Create a new pipeline event for tracking."""
    event = {
        "id": query_id,
        "query": query,
        "timestamp": datetime.now().isoformat(),
        "steps": [],
        "current_step": None,
        "completed": False
    }
    pipeline_events.append(event)
    if len(pipeline_events) > 20:
        pipeline_events.pop(0)
    return event

async def update_pipeline_step_async(event: dict, step_name: str, status: str, details: dict = None):
    """Update a pipeline step and broadcast to dashboard."""
    step = {
        "name": step_name,
        "status": status,
        "timestamp": datetime.now().isoformat(),
        "details": details or {}
    }
    event["steps"].append(step)
    event["current_step"] = step_name if status == "running" else None

    # Broadcast to all connected dashboards
    await broadcast_to_dashboard({
        "type": "pipeline_update",
        "event": event
    })

def update_pipeline_step(event: dict, step_name: str, status: str, details: dict = None):
    """Update a pipeline step (sync version for non-async contexts)."""
    step = {
        "name": step_name,
        "status": status,
        "timestamp": datetime.now().isoformat(),
        "details": details or {}
    }
    event["steps"].append(step)
    event["current_step"] = step_name if status == "running" else None

@app.websocket("/ws/dashboard")
async def dashboard_websocket(websocket: WebSocket):
    """WebSocket endpoint for real-time dashboard updates."""
    await websocket.accept()
    dashboard_connections.append(websocket)
    print(f"📊 Dashboard connected. Total connections: {len(dashboard_connections)}")

    try:
        # Send current state on connect
        await websocket.send_text(json.dumps({
            "type": "init",
            "analytics": {
                "total_queries": analytics["total_queries"],
                "successful_queries": analytics["successful_queries"],
                "rejected_queries": analytics["rejected_queries"],
                "emergency_queries": analytics["emergency_queries"],
                "success_rate": round(analytics["successful_queries"] / max(analytics["total_queries"], 1) * 100, 1),
                "avg_response_time_ms": round(analytics["avg_response_time_ms"], 0),
                "intents": dict(analytics["intents"]),
                "databases": dict(analytics["databases"]),
            },
            "recent_events": pipeline_events[-5:]
        }))

        # Keep connection alive
        while True:
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
            except asyncio.TimeoutError:
                # Send heartbeat
                await websocket.send_text(json.dumps({"type": "heartbeat"}))
    except WebSocketDisconnect:
        pass
    finally:
        if websocket in dashboard_connections:
            dashboard_connections.remove(websocket)
        print(f"📊 Dashboard disconnected. Total connections: {len(dashboard_connections)}")

@app.get("/analytics")
async def get_analytics():
    """Get analytics summary."""
    return {
        "total_queries": analytics["total_queries"],
        "successful_queries": analytics["successful_queries"],
        "rejected_queries": analytics["rejected_queries"],
        "emergency_queries": analytics["emergency_queries"],
        "success_rate": round(analytics["successful_queries"] / max(analytics["total_queries"], 1) * 100, 1),
        "avg_response_time_ms": round(analytics["avg_response_time_ms"], 0),
        "intents": dict(analytics["intents"]),
        "databases": dict(analytics["databases"]),
        "entity_types": dict(analytics["entity_types"]),
        "queries_per_hour": dict(list(analytics["queries_per_hour"].items())[-24:]),  # Last 24 hours
        "recent_queries": analytics["recent_queries"][-20:]  # Last 20 for display
    }

@app.get("/analytics/pipeline")
async def get_pipeline_events():
    """Get recent pipeline events for visualization."""
    return {
        "events": pipeline_events[-10:]  # Last 10 pipeline executions
    }

@app.get("/analytics/system")
async def get_system_info():
    """Get system/index information."""
    return {
        "indices": {
            name: {
                "records": idx.ntotal,
                "has_bm25": name in bm25_indices
            }
            for name, idx in indices.items()
        },
        "models": {
            "model_a": "Bio-ClinicalBERT Router (Gatekeeper)",
            "model_b": "Bio-ClinicalBERT Specialist",
            "embedder": "all-MiniLM-L6-v2",
            "llm": "gpt-4o-mini"
        },
        "pipeline_steps": [
            {"id": "query_rewrite", "name": "Query Rewriting", "description": "Resolves pronouns using conversation history"},
            {"id": "emergency", "name": "Emergency Detection", "description": "Checks for emergency keywords"},
            {"id": "guardrail", "name": "LLM Guardrail", "description": "Validates medical relevance"},
            {"id": "model_a", "name": "Model A Router", "description": "Primary intent classification"},
            {"id": "pubmed_bypass", "name": "PubMed Bypass", "description": "Research keyword detection"},
            {"id": "model_b", "name": "Model B Specialist", "description": "Specialized intent refinement"},
            {"id": "entity_class", "name": "Entity Classification", "description": "Drug vs Condition detection"},
            {"id": "retrieval", "name": "Hybrid Retrieval", "description": "FAISS + BM25 search with RRF"},
            {"id": "generation", "name": "LLM Generation", "description": "Answer synthesis with context"}
        ]
    }

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard():
    """Serve the real-time analytics dashboard with WebSocket support."""
    html = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MediAssist Pipeline Monitor</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="https://unpkg.com/lucide@latest"></script>
    <style>
        @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }
        @keyframes slideIn { from { opacity: 0; transform: translateY(-10px); } to { opacity: 1; transform: translateY(0); } }
        @keyframes glow { 0%, 100% { box-shadow: 0 0 5px rgba(59, 130, 246, 0.5); } 50% { box-shadow: 0 0 20px rgba(59, 130, 246, 0.8); } }
        .pulse { animation: pulse 1s infinite; }
        .slide-in { animation: slideIn 0.3s ease-out; }
        .glow { animation: glow 1.5s infinite; }
        .step-idle { border-color: #E5E7EB; background: #F9FAFB; }
        .step-running { border-color: #3B82F6; background: linear-gradient(135deg, #EFF6FF, #DBEAFE); }
        .step-completed { border-color: #10B981; background: linear-gradient(135deg, #D1FAE5, #A7F3D0); }
        .step-skipped { border-color: #9CA3AF; background: #F3F4F6; opacity: 0.6; }
        .connector { transition: background-color 0.3s ease; }
        .log-entry { font-family: 'Monaco', 'Menlo', monospace; }
    </style>
</head>
<body class="bg-slate-900 min-h-screen text-white">
    <!-- Header -->
    <nav class="bg-slate-800 border-b border-slate-700 px-6 py-4 sticky top-0 z-50">
        <div class="max-w-7xl mx-auto flex items-center justify-between">
            <div class="flex items-center gap-4">
                <div class="w-10 h-10 bg-blue-600 rounded-lg flex items-center justify-center">
                    <i data-lucide="activity" class="w-6 h-6 text-white"></i>
                </div>
                <div>
                    <h1 class="text-xl font-bold">MediAssist Pipeline Monitor</h1>
                    <p class="text-sm text-slate-400">Real-time RAG Processing Dashboard</p>
                </div>
            </div>
            <div class="flex items-center gap-4">
                <div id="connectionStatus" class="flex items-center gap-2 px-3 py-1.5 rounded-full bg-slate-700">
                    <div id="statusDot" class="w-2 h-2 rounded-full bg-yellow-500"></div>
                    <span id="statusText" class="text-sm text-slate-300">Connecting...</span>
                </div>
                <div class="text-sm text-slate-400">
                    <span id="queryCount">0</span> queries processed
                </div>
            </div>
        </div>
    </nav>

    <main class="max-w-7xl mx-auto p-6">
        <!-- Current Query Section -->
        <div id="currentQuerySection" class="mb-6 hidden">
            <div class="bg-slate-800 rounded-xl border border-slate-700 p-6 slide-in">
                <div class="flex items-center gap-3 mb-4">
                    <div id="processingIndicator" class="w-3 h-3 rounded-full bg-blue-500 pulse"></div>
                    <h2 id="processingTitle" class="text-lg font-semibold">Processing Query</h2>
                    <span id="processingTime" class="text-sm text-slate-400 ml-auto">0ms</span>
                </div>
                <div class="bg-slate-900 rounded-lg p-4 mb-4">
                    <p id="currentQuery" class="text-lg text-blue-300 font-medium"></p>
                </div>

                <!-- Pipeline Steps -->
                <div id="pipelineSteps" class="space-y-3">
                </div>
            </div>
        </div>

        <!-- Stats Row -->
        <div class="grid grid-cols-4 gap-4 mb-6">
            <div class="bg-slate-800 rounded-xl border border-slate-700 p-4">
                <div class="flex items-center gap-3">
                    <div class="w-10 h-10 bg-blue-500/20 rounded-lg flex items-center justify-center">
                        <i data-lucide="message-circle" class="w-5 h-5 text-blue-400"></i>
                    </div>
                    <div>
                        <p id="totalQueries" class="text-2xl font-bold">0</p>
                        <p class="text-xs text-slate-400">Total Queries</p>
                    </div>
                </div>
            </div>
            <div class="bg-slate-800 rounded-xl border border-slate-700 p-4">
                <div class="flex items-center gap-3">
                    <div class="w-10 h-10 bg-emerald-500/20 rounded-lg flex items-center justify-center">
                        <i data-lucide="check-circle" class="w-5 h-5 text-emerald-400"></i>
                    </div>
                    <div>
                        <p id="successRate" class="text-2xl font-bold">0%</p>
                        <p class="text-xs text-slate-400">Success Rate</p>
                    </div>
                </div>
            </div>
            <div class="bg-slate-800 rounded-xl border border-slate-700 p-4">
                <div class="flex items-center gap-3">
                    <div class="w-10 h-10 bg-cyan-500/20 rounded-lg flex items-center justify-center">
                        <i data-lucide="zap" class="w-5 h-5 text-cyan-400"></i>
                    </div>
                    <div>
                        <p id="avgTime" class="text-2xl font-bold">0ms</p>
                        <p class="text-xs text-slate-400">Avg Response</p>
                    </div>
                </div>
            </div>
            <div class="bg-slate-800 rounded-xl border border-slate-700 p-4">
                <div class="flex items-center gap-3">
                    <div class="w-10 h-10 bg-red-500/20 rounded-lg flex items-center justify-center">
                        <i data-lucide="alert-triangle" class="w-5 h-5 text-red-400"></i>
                    </div>
                    <div>
                        <p id="emergencies" class="text-2xl font-bold">0</p>
                        <p class="text-xs text-slate-400">Emergencies</p>
                    </div>
                </div>
            </div>
        </div>

        <div class="grid grid-cols-3 gap-6">
            <!-- Live Log -->
            <div class="col-span-2 bg-slate-800 rounded-xl border border-slate-700 p-6">
                <div class="flex items-center justify-between mb-4">
                    <h2 class="text-lg font-semibold flex items-center gap-2">
                        <i data-lucide="terminal" class="w-5 h-5 text-slate-400"></i>
                        Pipeline Log
                    </h2>
                    <button onclick="clearLog()" class="text-xs text-slate-400 hover:text-white px-2 py-1 rounded bg-slate-700">Clear</button>
                </div>
                <div id="liveLog" class="bg-slate-900 rounded-lg p-4 h-96 overflow-y-auto font-mono text-sm space-y-1">
                    <p class="text-slate-500">Waiting for queries...</p>
                </div>
            </div>

            <!-- Side Panel -->
            <div class="space-y-6">
                <!-- Intent Distribution -->
                <div class="bg-slate-800 rounded-xl border border-slate-700 p-4">
                    <h3 class="text-sm font-semibold text-slate-300 mb-3">Intent Distribution</h3>
                    <div id="intentChart" class="space-y-2">
                        <p class="text-xs text-slate-500">No data yet</p>
                    </div>
                </div>

                <!-- Database Usage -->
                <div class="bg-slate-800 rounded-xl border border-slate-700 p-4">
                    <h3 class="text-sm font-semibold text-slate-300 mb-3">Database Routing</h3>
                    <div id="databaseChart" class="space-y-2">
                        <p class="text-xs text-slate-500">No data yet</p>
                    </div>
                </div>

                <!-- Recent Queries -->
                <div class="bg-slate-800 rounded-xl border border-slate-700 p-4">
                    <h3 class="text-sm font-semibold text-slate-300 mb-3">Recent Queries</h3>
                    <div id="recentQueries" class="space-y-2 max-h-48 overflow-y-auto">
                        <p class="text-xs text-slate-500">No queries yet</p>
                    </div>
                </div>
            </div>
        </div>
    </main>

    <script>
        let ws = null;
        let currentEvent = null;
        let startTime = null;
        let timerInterval = null;
        let logEntries = [];
        let lastFinishedEventId = null;

        const PIPELINE_STEPS = [
            { id: 'query_rewrite', name: 'Query Rewriting', icon: 'edit-3', desc: 'Resolving pronouns & references' },
            { id: 'emergency', name: 'Emergency Detection', icon: 'alert-circle', desc: 'Checking for emergency keywords' },
            { id: 'guardrail', name: 'LLM Guardrail', icon: 'shield', desc: 'Validating medical relevance' },
            { id: 'model_a', name: 'Model A Router', icon: 'git-branch', desc: 'Bio-ClinicalBERT intent classification' },
            { id: 'pubmed_bypass', name: 'PubMed Bypass', icon: 'file-text', desc: 'Research keyword detection' },
            { id: 'model_b', name: 'Model B Specialist', icon: 'cpu', desc: 'Specialized intent refinement' },
            { id: 'entity_class', name: 'Entity Classification', icon: 'tag', desc: 'Drug vs Condition detection' },
            { id: 'retrieval', name: 'Hybrid Retrieval', icon: 'search', desc: 'FAISS + BM25 with RRF fusion' },
            { id: 'generation', name: 'LLM Generation', icon: 'sparkles', desc: 'GPT-4o-mini answer synthesis' }
        ];

        const DB_COLORS = { drug: '#10B981', condition: '#14B8A6', pubmed: '#06B6D4', semantic: '#6366F1' };
        const INTENT_COLORS = { definition: '#3B82F6', treatment: '#10B981', symptoms: '#F59E0B', risks: '#EF4444', research: '#8B5CF6', causes: '#EC4899', prevention: '#06B6D4', medical_action: '#6366F1' };

        function connectWebSocket() {
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            ws = new WebSocket(`${protocol}//${window.location.host}/ws/dashboard`);

            ws.onopen = () => {
                document.getElementById('statusDot').className = 'w-2 h-2 rounded-full bg-emerald-500';
                document.getElementById('statusText').textContent = 'Connected';
                addLog('system', 'Connected to MediAssist backend');
            };

            ws.onclose = () => {
                document.getElementById('statusDot').className = 'w-2 h-2 rounded-full bg-red-500';
                document.getElementById('statusText').textContent = 'Disconnected';
                addLog('error', 'Connection lost. Reconnecting...');
                setTimeout(connectWebSocket, 3000);
            };

            ws.onerror = () => {
                document.getElementById('statusDot').className = 'w-2 h-2 rounded-full bg-red-500';
                document.getElementById('statusText').textContent = 'Error';
            };

            ws.onmessage = (event) => {
                const data = JSON.parse(event.data);
                handleMessage(data);
            };
        }

        function setProcessingUiActive(active) {
            const dot = document.getElementById('processingIndicator');
            const title = document.getElementById('processingTitle');
            if (!dot || !title) return;
            if (active) {
                dot.className = 'w-3 h-3 rounded-full bg-blue-500 pulse';
                title.textContent = 'Processing Query';
            } else {
                dot.className = 'w-3 h-3 rounded-full bg-emerald-500';
                title.textContent = 'Pipeline Complete';
            }
        }

        function finishPipelineRun(event, responseTimeMs) {
            if (event && event.id && lastFinishedEventId === event.id) return;
            if (event && event.id) lastFinishedEventId = event.id;

            if (timerInterval) {
                clearInterval(timerInterval);
                timerInterval = null;
            }
            let ms = responseTimeMs;
            if (ms == null && startTime != null) ms = Date.now() - startTime;
            if (ms != null) {
                document.getElementById('processingTime').textContent = ms + 'ms';
                addLog('complete', `Pipeline complete in ${ms}ms`);
            }
            setProcessingUiActive(false);
            fetchStats();
        }

        function handleMessage(data) {
            if (data.type === 'init') {
                updateStats(data.analytics);
                if (data.recent_events?.length > 0) {
                    data.recent_events.forEach(e => addLog('info', `Previous: "${e.query.substring(0, 50)}..."`));
                }
            } else if (data.type === 'pipeline_update') {
                handlePipelineUpdate(data.event);
            } else if (data.type === 'pipeline_complete') {
                if (data.event) {
                    currentEvent = data.event;
                    renderPipeline(data.event);
                }
                finishPipelineRun(data.event, data.response_time_ms);
            } else if (data.type === 'heartbeat') {
                // Keep alive
            }
        }

        function handlePipelineUpdate(event) {
            currentEvent = event;
            const section = document.getElementById('currentQuerySection');
            section.classList.remove('hidden');

            // Update query display
            document.getElementById('currentQuery').textContent = event.query;

            // Start timer if new query (first step of a fresh run)
            if (event.steps.length === 1 && event.steps[0].status === 'running') {
                setProcessingUiActive(true);
                startTime = Date.now();
                if (timerInterval) clearInterval(timerInterval);
                timerInterval = setInterval(() => {
                    document.getElementById('processingTime').textContent = (Date.now() - startTime) + 'ms';
                }, 50);
                addLog('query', `New query: "${event.query}"`);
            }

            // Update pipeline visualization
            renderPipeline(event);

            // Log step updates
            const latestStep = event.steps[event.steps.length - 1];
            if (latestStep) {
                const stepInfo = PIPELINE_STEPS.find(s => s.id === latestStep.name) || { name: latestStep.name };
                const details = latestStep.details ? JSON.stringify(latestStep.details) : '';

                if (latestStep.status === 'running') {
                    addLog('step', `▶ ${stepInfo.name}`);
                } else if (latestStep.status === 'completed') {
                    addLog('success', `✓ ${stepInfo.name} ${details ? '→ ' + formatDetails(latestStep.details) : ''}`);
                } else if (latestStep.status === 'skipped') {
                    addLog('skip', `○ ${stepInfo.name} (skipped)`);
                }
            }

            if (event.completed) {
                finishPipelineRun(event, null);
            }
        }

        function formatDetails(details) {
            if (!details) return '';
            const parts = [];
            if (details.intent) parts.push(`intent: ${details.intent}`);
            if (details.confidence) parts.push(`conf: ${(details.confidence * 100).toFixed(1)}%`);
            if (details.entity_type) parts.push(`entity: ${details.entity_type}`);
            if (details.database) parts.push(`db: ${details.database}`);
            if (details.docs_retrieved) parts.push(`docs: ${details.docs_retrieved}`);
            if (details.rewritten) parts.push(`→ "${details.rewritten}"`);
            if (details.detected !== undefined) parts.push(details.detected ? '⚠ DETECTED' : 'clear');
            if (details.result) parts.push(details.result);
            return parts.join(' | ');
        }

        function latestStepFor(event, stepId) {
            for (let i = event.steps.length - 1; i >= 0; i--) {
                if (event.steps[i].name === stepId) return event.steps[i];
            }
            return null;
        }

        function renderPipeline(event) {
            const container = document.getElementById('pipelineSteps');

            container.innerHTML = PIPELINE_STEPS.map((step, idx) => {
                const stepData = latestStepFor(event, step.id);
                const status = stepData?.status || 'idle';
                const isLast = idx === PIPELINE_STEPS.length - 1;

                let statusClass = 'step-idle';
                let iconBg = 'bg-slate-600';
                let textColor = 'text-slate-400';

                if (status === 'running') {
                    statusClass = 'step-running glow';
                    iconBg = 'bg-blue-500';
                    textColor = 'text-blue-300';
                } else if (status === 'completed') {
                    statusClass = 'step-completed';
                    iconBg = 'bg-emerald-500';
                    textColor = 'text-emerald-300';
                } else if (status === 'skipped') {
                    statusClass = 'step-skipped';
                    iconBg = 'bg-slate-600';
                    textColor = 'text-slate-500';
                }

                let details = '';
                if (stepData?.details && Object.keys(stepData.details).length > 0) {
                    details = `<div class="mt-2 grid grid-cols-2 gap-2 text-xs">
                        ${Object.entries(stepData.details).map(([k, v]) => `
                            <div class="bg-slate-800/50 rounded px-2 py-1">
                                <span class="text-slate-500">${k}:</span>
                                <span class="text-slate-300 ml-1">${typeof v === 'number' ? (v < 1 ? (v * 100).toFixed(1) + '%' : v) : JSON.stringify(v)}</span>
                            </div>
                        `).join('')}
                    </div>`;
                }

                return `
                    <div class="flex gap-4 ${status === 'running' ? 'slide-in' : ''}">
                        <div class="flex flex-col items-center">
                            <div class="w-10 h-10 rounded-xl ${iconBg} flex items-center justify-center ${status === 'running' ? 'pulse' : ''} transition-all duration-300">
                                <i data-lucide="${status === 'completed' ? 'check' : status === 'skipped' ? 'minus' : step.icon}" class="w-5 h-5 text-white"></i>
                            </div>
                            ${!isLast ? `<div class="w-0.5 h-full min-h-[20px] connector ${status === 'completed' || status === 'skipped' ? 'bg-emerald-500' : 'bg-slate-700'}"></div>` : ''}
                        </div>
                        <div class="flex-1 pb-4 ${statusClass} rounded-lg px-4 py-3 border transition-all duration-300">
                            <div class="flex items-center justify-between">
                                <p class="font-semibold ${textColor}">${step.name}</p>
                                ${status === 'running' ? '<span class="text-xs text-blue-400 pulse">Processing...</span>' : ''}
                                ${status === 'completed' ? '<span class="text-xs text-emerald-400">Done</span>' : ''}
                            </div>
                            <p class="text-xs text-slate-500 mt-0.5">${step.desc}</p>
                            ${details}
                        </div>
                    </div>
                `;
            }).join('');

            lucide.createIcons();
        }

        function addLog(type, message) {
            const colors = {
                system: 'text-slate-500',
                query: 'text-blue-400',
                step: 'text-slate-400',
                success: 'text-emerald-400',
                skip: 'text-slate-500',
                complete: 'text-cyan-400',
                error: 'text-red-400',
                info: 'text-slate-500'
            };

            const time = new Date().toLocaleTimeString();
            const entry = `<div class="log-entry ${colors[type] || 'text-slate-400'} slide-in"><span class="text-slate-600">[${time}]</span> ${message}</div>`;

            const log = document.getElementById('liveLog');
            if (log.querySelector('.text-slate-500:only-child')) {
                log.innerHTML = '';
            }
            log.innerHTML += entry;
            log.scrollTop = log.scrollHeight;

            // Keep only last 100 entries
            while (log.children.length > 100) {
                log.removeChild(log.firstChild);
            }
        }

        function clearLog() {
            document.getElementById('liveLog').innerHTML = '<p class="text-slate-500">Log cleared...</p>';
        }

        async function fetchStats() {
            try {
                const response = await fetch('/analytics');
                const data = await response.json();
                updateStats(data);
                updateCharts(data);
                updateRecentQueries(data.recent_queries);
            } catch (err) {
                console.error('Failed to fetch stats:', err);
            }
        }

        function updateStats(data) {
            document.getElementById('totalQueries').textContent = data.total_queries || 0;
            document.getElementById('queryCount').textContent = data.total_queries || 0;
            document.getElementById('successRate').textContent = (data.success_rate || 0) + '%';
            document.getElementById('avgTime').textContent = Math.round(data.avg_response_time_ms || 0) + 'ms';
            document.getElementById('emergencies').textContent = data.emergency_queries || 0;
        }

        function updateCharts(data) {
            // Intent chart
            const intentContainer = document.getElementById('intentChart');
            const intents = data.intents || {};
            const totalIntents = Object.values(intents).reduce((a, b) => a + b, 0) || 1;

            if (Object.keys(intents).length === 0) {
                intentContainer.innerHTML = '<p class="text-xs text-slate-500">No data yet</p>';
            } else {
                intentContainer.innerHTML = Object.entries(intents)
                    .sort((a, b) => b[1] - a[1])
                    .slice(0, 5)
                    .map(([intent, count]) => {
                        const pct = Math.round(count / totalIntents * 100);
                        const color = INTENT_COLORS[intent] || '#6B7280';
                        return `
                            <div>
                                <div class="flex justify-between text-xs mb-1">
                                    <span class="text-slate-400">${intent}</span>
                                    <span class="text-slate-500">${pct}%</span>
                                </div>
                                <div class="h-1.5 bg-slate-700 rounded-full overflow-hidden">
                                    <div class="h-full rounded-full" style="width: ${pct}%; background: ${color}"></div>
                                </div>
                            </div>
                        `;
                    }).join('');
            }

            // Database chart
            const dbContainer = document.getElementById('databaseChart');
            const dbs = data.databases || {};
            const totalDbs = Object.values(dbs).reduce((a, b) => a + b, 0) || 1;

            if (Object.keys(dbs).length === 0) {
                dbContainer.innerHTML = '<p class="text-xs text-slate-500">No data yet</p>';
            } else {
                dbContainer.innerHTML = Object.entries(dbs)
                    .sort((a, b) => b[1] - a[1])
                    .map(([db, count]) => {
                        const pct = Math.round(count / totalDbs * 100);
                        const color = DB_COLORS[db] || '#6B7280';
                        return `
                            <div>
                                <div class="flex justify-between text-xs mb-1">
                                    <span class="text-slate-400">${db.toUpperCase()}</span>
                                    <span class="text-slate-500">${pct}%</span>
                                </div>
                                <div class="h-1.5 bg-slate-700 rounded-full overflow-hidden">
                                    <div class="h-full rounded-full" style="width: ${pct}%; background: ${color}"></div>
                                </div>
                            </div>
                        `;
                    }).join('');
            }
        }

        function updateRecentQueries(queries) {
            const container = document.getElementById('recentQueries');
            if (!queries || queries.length === 0) {
                container.innerHTML = '<p class="text-xs text-slate-500">No queries yet</p>';
                return;
            }

            container.innerHTML = queries.slice(-5).reverse().map(q => {
                const statusColors = { success: 'bg-emerald-500', rejected: 'bg-red-500', emergency: 'bg-amber-500' };
                return `
                    <div class="flex items-start gap-2 text-xs">
                        <div class="w-1.5 h-1.5 rounded-full ${statusColors[q.status] || 'bg-slate-500'} mt-1.5 flex-shrink-0"></div>
                        <div class="min-w-0">
                            <p class="text-slate-300 truncate">${q.query}</p>
                            <p class="text-slate-600">${q.intent || 'unknown'} • ${q.response_time_ms}ms</p>
                        </div>
                    </div>
                `;
            }).join('');
        }

        // Initialize
        connectWebSocket();
        fetchStats();
        lucide.createIcons();
    </script>
</body>
</html>
    """
    return html

# --- HYBRID SEARCH FUNCTION ---
def general_retrieval_source() -> tuple[str, str]:
    if "semantic" in indices:
        return "semantic", "SEMANTIC LAYER (HealthCareMagic)"
    return "condition", "OFFICIAL CONDITION AUTHORITY (NIH)"


def hybrid_search(query: str, db_name: str, k: int = 3) -> list[str]:
    """
    Perform hybrid search combining FAISS (dense) and BM25 (sparse) results
    using Reciprocal Rank Fusion (RRF).
    """
    # Dense search (FAISS)
    query_vector = embedder.encode([query]).astype('float32')
    faiss_k = min(k * 3, indices[db_name].ntotal)  # Get more candidates for fusion
    faiss_distances, faiss_indices = indices[db_name].search(query_vector, faiss_k)

    # Initialize RRF scores with FAISS results
    rrf_scores = {}
    for rank, idx in enumerate(faiss_indices[0]):
        if idx != -1:
            rrf_scores[int(idx)] = 1.0 / (60 + rank)  # RRF constant = 60

    # Sparse search (BM25) - only if BM25 index exists
    if db_name in bm25_indices:
        tokenized_query = query.lower().split()
        bm25_scores = bm25_indices[db_name].get_scores(tokenized_query)
        bm25_top_k = min(k * 3, len(bm25_scores))
        bm25_top_indices = np.argsort(bm25_scores)[::-1][:bm25_top_k]

        # Add BM25 RRF scores
        for rank, idx in enumerate(bm25_top_indices):
            idx = int(idx)
            if idx not in rrf_scores:
                rrf_scores[idx] = 0
            rrf_scores[idx] += 1.0 / (60 + rank)

    # Sort by combined RRF score and take top-k
    sorted_indices = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)[:k]

    return [texts[db_name][i] for i in sorted_indices]

class HistoryMessage(BaseModel):
    role: Literal['user', 'assistant']
    content: str = Field(min_length=1, max_length=12000)

class QueryRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=20)

@app.post("/predict")
async def predict(request: QueryRequest):
    original_query = request.text
    user_query = original_query
    query_lower = user_query.lower()
    print(f"\n🔍 Query: '{user_query}'")

    # --- STEP 0: QUERY REWRITING (Resolve pronouns/references using history) ---
    rewritten_query = None
    clarification = None
    if request.history:
        try:
            resolution = await asyncio.to_thread(rewrite_followup, llm_client, original_query, request.history)
            clarification = resolution['clarification']
            if not clarification:
                user_query = resolution['question']
                rewritten_query = user_query if user_query != original_query else None
        except Exception:
            clarification = 'Could you include the medication, condition, or topic you mean in your question?'
    # Preserve current urgent language in safety detection even after context resolution.
    query_lower = (original_query + ' ' + user_query).lower()

    # --- STEP 0.5: EMERGENCY DETECTION ---
    emergency_keywords = [
        # Life-threatening symptoms
        "heart attack", "chest pain", "can't breathe", "cannot breathe", "difficulty breathing",
        "stroke", "seizure", "unconscious", "passed out", "not breathing",
        "choking", "severe bleeding", "heavy bleeding", "blood loss",
        # Mental health emergencies
        "suicide", "suicidal", "kill myself", "end my life", "want to die",
        "self harm", "self-harm", "cutting myself", "hurt myself",
        # Overdose/poisoning
        "overdose", "overdosed", "took too many pills", "poisoning", "poisoned",
        "swallowed", "ingested poison",
        # Severe allergic reactions
        "anaphylaxis", "throat swelling", "can't swallow", "severe allergic",
        # Trauma
        "severe injury", "head injury", "major accident", "car accident",
        "broken bone sticking out", "deep wound",
        # Other emergencies
        "losing consciousness", "vision loss", "sudden blindness",
        "severe burn", "electric shock", "drowning"
    ]

    is_emergency = any(keyword in query_lower for keyword in emergency_keywords)

    if is_emergency:
        print("🚨 EMERGENCY DETECTED - Providing emergency response")
        emergency_response = """⚠️ THIS SOUNDS LIKE A MEDICAL EMERGENCY ⚠️

Please take immediate action:

🚑 CALL 911 (or your local emergency number) IMMEDIATELY

While waiting for help:
• Stay calm and stay with the person
• Do not move them unless they are in immediate danger
• If trained, provide first aid (CPR, stop bleeding, etc.)
• Keep the person warm and comfortable

📞 Emergency Resources:
• Emergency Services: 911
• Poison Control: 1-800-222-1222
• Suicide Prevention Lifeline: 988
• Crisis Text Line: Text HOME to 741741

I am an AI assistant and cannot provide emergency medical care. Please seek professional help immediately."""

        return {
            "status": "emergency",
            "original_query": original_query,
            "rewritten_query": rewritten_query,
            "is_emergency": True,
            "final_answer": emergency_response
        }

    if clarification:
        return {'status': 'clarification', 'final_answer': clarification, 'original_query': original_query}

    # --- STEP 1: THE STRICT LLM GUARDRAIL (FAIL-CLOSED) ---
    print("🛡️ Running LLM Boolean Filter...")
    system_prompt = """You are a strict boolean classifier for a medical AI system. Your ONLY job is to determine if the user's input is a genuine inquiry about human health, medicine, clinical research, or biology.

RULES:
1. If the query involves vehicles, software, coding, hardware, mechanics, or any non-human system (e.g., "my Honda", "diagnose bad python code"), output EXACTLY: NON_MEDICAL
2. If the query involves general logistics, scheduling, or unrelated chit-chat, output EXACTLY: NON_MEDICAL
3. If the query involves human symptoms, drug dosages, disease definitions, or clinical literature, output EXACTLY: MEDICAL

Output ONLY the single classification word. Provide zero explanation."""

    try:
        response = llm_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_query}
            ],
            temperature=0.0,
            max_tokens=10
        )
        judge_output = response.choices[0].message.content.strip().upper()
    except Exception as e:
        print(f"⚠️ LLM API Error: {e}")
        judge_output = "ERROR"

    if "MEDICAL" not in judge_output or "NON" in judge_output:
        print(f"🛑 Request Blocked. Judge output was: {judge_output}")
        return {
            "status": "rejected",
            "reason": "out_of_domain",
            "final_answer": "I can only assist with medical, clinical, or health-related inquiries. Please rephrase your question."
        }

    # --- STEP 2: PRIMARY INTENT (Model A does the work) ---
    res_a = model_a(user_query)[0]
    intent_a = res_a['label']
    score_a = res_a['score']
    print(f"🚦 Model A Decision: {intent_a} (Confidence: {score_a:.2%})")

    # --- STEP 3: THE PUBMED BYPASS ---
    research_keywords = ["research", "study", "trial", "literature", "pubmed", "evidence"]
    if any(word in query_lower for word in research_keywords):
        print("🔬 Semantic Trigger: Routing to Academic Literature.")
        final_intent = "research"
    else:
        final_intent = intent_a

    # --- STEP 4: SPECIALIST HANDOFF (Model B does the work) ---
    if final_intent == "medical_action":
        res_b = model_b(user_query)[0]
        final_intent = res_b['label']
        score_b = res_b['score']
        print(f"🩺 Model B Specialist Decision: {final_intent} (Confidence: {score_b:.2%})")

    # --- STEP 5: ENTITY CLASSIFICATION + DATABASE MAPPING ---
    entity_type = None

    # For intents that could apply to either drugs or conditions, classify the entity
    if final_intent in ["definition", "risks", "symptoms", "causes", "prevention"]:
        print("🔬 Classifying entity type (drug vs condition)...")
        entity_prompt = f"""Classify what type of medical entity this query is primarily asking about.

RULES:
- DRUG: medications, pills, prescriptions, supplements, vaccines (e.g., metformin, aspirin, ibuprofen, lisinopril)
- CONDITION: diseases, disorders, syndromes, symptoms, infections (e.g., diabetes, migraine, strep throat, hypertension)
- GENERAL: lifestyle, general health advice, or unclear

Query: "{user_query}"

Output EXACTLY one word: DRUG, CONDITION, or GENERAL"""

        try:
            entity_response = llm_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": entity_prompt}],
                temperature=0.0,
                max_tokens=10
            )
            entity_type = entity_response.choices[0].message.content.strip().upper()
            print(f"🏷️ Entity Type: {entity_type}")
        except Exception as e:
            print(f"⚠️ Entity classification failed: {e}")
            entity_type = "GENERAL"

    # Database mapping with entity awareness
    selected_db, source_tag = general_retrieval_source()

    if final_intent == "treatment":
        selected_db = "drug"
        source_tag = "OFFICIAL DRUG AUTHORITY (FDA)"
    elif final_intent == "research":
        selected_db = "pubmed"
        source_tag = "ACADEMIC LITERATURE (PubMed QA)"
    elif final_intent == "other":
        return {
            "status": "rejected",
            "model_a_intent": "other",
            "confidence": round(score_a, 4),
            "final_answer": "I am unable to process this request as it falls outside my current clinical scope."
        }
    elif entity_type == "DRUG":
        selected_db = "drug"
        source_tag = "OFFICIAL DRUG AUTHORITY (FDA)"
    elif entity_type == "CONDITION":
        selected_db = "condition"
        source_tag = "OFFICIAL CONDITION AUTHORITY (NIH)"

    # --- STEP 6: FAISS RETRIEVAL (WITH GRACEFUL FAIL) ---
    if selected_db not in indices:
        print(f"❌ CRITICAL: The requested database '{selected_db}' is not loaded.")
        return {
            "status": "error",
            "reason": "missing_database_index",
            "missing_db": selected_db,
            "final_answer": f"I apologize, but my connection to the {source_tag} is currently offline."
        }

    print(f"📂 Searching {selected_db.upper()} index (hybrid)...")
    k = 2 if selected_db in ["drug", "condition", "pubmed"] else 3
    retrieved_texts = hybrid_search(user_query, selected_db, k=k)

    context_string = numbered_context(retrieved_texts)

    # --- STEP 7: LLM PROMPT FACTORY ---
    recent_history = request.history[-10:]
    history_block = ""
    if recent_history:
        turns = []
        for msg in recent_history:
            label = "User" if msg.role == "user" else "Assistant"
            turns.append(f"{label}: {msg.content}")
        history_block = "CONVERSATION HISTORY:\n" + "\n".join(turns) + "\n\n"

    llm_prompt = f"""
You are MediAssist, an AI clinical assistant. Answer the user's question using ONLY the provided context.
If the conversation history is provided, use it only to understand references, not as medical evidence.
Cite supporting retrieved excerpts with [1], [2], etc. Use only provided numbers. Cite each factual paragraph. If the excerpts do not support an answer, say so. Never invent a reference.

SOURCE RELIABILITY TAG: [{source_tag}]
- Retrieved material may be incomplete or outdated. Do not present it as infallible or give personalized diagnosis or dosing.
- If the tag says "ACADEMIC LITERATURE", summarize the clinical findings neutrally.
- If the tag says "SEMANTIC LAYER", treat context as conversational guidance; include medical disclaimers.

{history_block}USER QUESTION: {user_query}

RETRIEVED CONTEXT:
{context_string}
"""

    # --- STEP 8: GENERATE FINAL ANSWER ---
    print("🤖 Generating final response with OpenAI...")
    try:
        final_response = llm_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "user", "content": llm_prompt}
            ],
            temperature=0.0,
            max_tokens=300
        )
        final_answer = final_response.choices[0].message.content.strip()
    except Exception as e:
        print(f"⚠️ LLM API Error during final generation: {e}")
        final_answer = "I encountered an error while generating the response. Please try again."

    return {
        "status": "success",
        "original_query": original_query,
        "rewritten_query": rewritten_query,
        "llm_judge_filter": judge_output,
        "model_a_intent": intent_a,
        "model_a_confidence": round(score_a, 4),
        "final_derived_intent": final_intent,
        "entity_type": entity_type,
        "database_used": selected_db,
        "source_tag": source_tag,
        "citations": citations_for(retrieved_texts, selected_db),
            "suggested_questions": suggested_questions(selected_db, original_query),
            "retrieved_context": retrieved_texts,
        "final_answer": final_answer
    }

@app.post("/predict/stream")
async def predict_stream(request: QueryRequest):
    """Streaming version of predict endpoint using Server-Sent Events with pipeline tracking."""
    original_query = request.text
    user_query = original_query
    query_lower = user_query.lower()
    start_time = time.time()
    query_id = f"{int(start_time * 1000)}"
    print(f"\n🔍 [STREAM] Query: '{user_query}'")

    # Create pipeline event for tracking
    pipeline_event = create_pipeline_event(query_id, original_query)

    async def generate():
        nonlocal user_query, query_lower
        rewritten_query = None
        final_status = "success"
        final_intent = None
        final_db = None
        final_entity = None

        # Emit pipeline start
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'start', 'query_id': query_id})}\n\n"

        # --- STEP 0: QUERY REWRITING ---
        await update_pipeline_step_async(pipeline_event, "query_rewrite", "running")
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'query_rewrite', 'status': 'running'})}\n\n"

        clarification = None
        if request.history:
            try:
                resolution = await asyncio.to_thread(rewrite_followup, llm_client, original_query, request.history)
                clarification = resolution['clarification']
                if not clarification:
                    user_query = resolution['question']
                    rewritten_query = user_query if user_query != original_query else None
            except Exception:
                clarification = 'Could you include the medication, condition, or topic you mean in your question?'
        query_lower = (original_query + ' ' + user_query).lower()
        await update_pipeline_step_async(pipeline_event, 'query_rewrite', 'completed', {'rewritten': rewritten_query})
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'query_rewrite', 'status': 'completed'})}\n\n"

        # --- STEP 0.5: EMERGENCY DETECTION ---
        await update_pipeline_step_async(pipeline_event, "emergency", "running")
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'emergency', 'status': 'running'})}\n\n"

        emergency_keywords = [
            "heart attack", "chest pain", "can't breathe", "cannot breathe", "difficulty breathing",
            "stroke", "seizure", "unconscious", "passed out", "not breathing",
            "choking", "severe bleeding", "heavy bleeding", "blood loss",
            "suicide", "suicidal", "kill myself", "end my life", "want to die",
            "self harm", "self-harm", "cutting myself", "hurt myself",
            "overdose", "overdosed", "took too many pills", "poisoning", "poisoned",
            "swallowed", "ingested poison",
            "anaphylaxis", "throat swelling", "can't swallow", "severe allergic",
            "severe injury", "head injury", "major accident", "car accident",
            "broken bone sticking out", "deep wound",
            "losing consciousness", "vision loss", "sudden blindness",
            "severe burn", "electric shock", "drowning"
        ]

        if any(keyword in query_lower for keyword in emergency_keywords):
            print("🚨 [STREAM] EMERGENCY DETECTED")
            await update_pipeline_step_async(pipeline_event, "emergency", "completed", {"detected": True})
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'emergency', 'status': 'completed', 'details': {'detected': True}})}\n\n"

            emergency_response = """⚠️ THIS SOUNDS LIKE A MEDICAL EMERGENCY ⚠️

Please take immediate action:

🚑 CALL 911 (or your local emergency number) IMMEDIATELY

While waiting for help:
• Stay calm and stay with the person
• Do not move them unless they are in immediate danger
• If trained, provide first aid (CPR, stop bleeding, etc.)
• Keep the person warm and comfortable

📞 Emergency Resources:
• Emergency Services: 911
• Poison Control: 1-800-222-1222
• Suicide Prevention Lifeline: 988
• Crisis Text Line: Text HOME to 741741

I am an AI assistant and cannot provide emergency medical care. Please seek professional help immediately."""

            pipeline_event["completed"] = True
            response_time = int((time.time() - start_time) * 1000)
            track_analytics({"query": original_query, "status": "emergency", "response_time_ms": response_time})
            await broadcast_to_dashboard({"type": "pipeline_complete", "event": pipeline_event, "response_time_ms": response_time})

            yield f"data: {json.dumps({'type': 'metadata', 'status': 'emergency', 'is_emergency': True, 'original_query': original_query, 'rewritten_query': rewritten_query})}\n\n"
            yield f"data: {json.dumps({'type': 'content', 'content': emergency_response})}\n\n"
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'complete', 'response_time_ms': response_time})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            return

        await update_pipeline_step_async(pipeline_event, "emergency", "completed", {"detected": False})
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'emergency', 'status': 'completed', 'details': {'detected': False}})}\n\n"

        if clarification:
            yield f"data: {json.dumps({'type': 'metadata', 'status': 'clarification', 'original_query': original_query})}\n\n"
            yield f"data: {json.dumps({'type': 'content', 'content': clarification})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            return

        # --- STEP 1: LLM GUARDRAIL ---
        await update_pipeline_step_async(pipeline_event, "guardrail", "running")
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'guardrail', 'status': 'running'})}\n\n"

        print("🛡️ [STREAM] Running LLM Boolean Filter...")
        system_prompt = """You are a strict boolean classifier for a medical AI system. Your ONLY job is to determine if the user's input is a genuine inquiry about human health, medicine, clinical research, or biology.

RULES:
1. If the query involves vehicles, software, coding, hardware, mechanics, or any non-human system (e.g., "my Honda", "diagnose bad python code"), output EXACTLY: NON_MEDICAL
2. If the query involves general logistics, scheduling, or unrelated chit-chat, output EXACTLY: NON_MEDICAL
3. If the query involves human symptoms, drug dosages, disease definitions, or clinical literature, output EXACTLY: MEDICAL

Output ONLY the single classification word. Provide zero explanation."""

        try:
            response = llm_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_query}
                ],
                temperature=0.0,
                max_tokens=10
            )
            judge_output = response.choices[0].message.content.strip().upper()
        except Exception as e:
            print(f"⚠️ [STREAM] LLM API Error: {e}")
            judge_output = "ERROR"

        if "MEDICAL" not in judge_output or "NON" in judge_output:
            print(f"🛑 [STREAM] Request Blocked: {judge_output}")
            await update_pipeline_step_async(pipeline_event, "guardrail", "completed", {"result": "blocked", "output": judge_output})
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'guardrail', 'status': 'completed', 'details': {'result': 'blocked'}})}\n\n"

            pipeline_event["completed"] = True
            response_time = int((time.time() - start_time) * 1000)
            track_analytics({"query": original_query, "status": "rejected", "response_time_ms": response_time})
            await broadcast_to_dashboard({"type": "pipeline_complete", "event": pipeline_event, "response_time_ms": response_time})

            yield f"data: {json.dumps({'type': 'metadata', 'status': 'rejected', 'reason': 'out_of_domain'})}\n\n"
            yield f"data: {json.dumps({'type': 'content', 'content': 'I can only assist with medical, clinical, or health-related inquiries. Please rephrase your question.'})}\n\n"
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'complete', 'response_time_ms': response_time})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            return

        await update_pipeline_step_async(pipeline_event, "guardrail", "completed", {"result": "passed"})
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'guardrail', 'status': 'completed', 'details': {'result': 'passed'}})}\n\n"

        # --- STEP 2: Model A Router ---
        await update_pipeline_step_async(pipeline_event, "model_a", "running")
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'model_a', 'status': 'running'})}\n\n"

        res_a = model_a(user_query)[0]
        intent_a = res_a['label']
        score_a = res_a['score']
        print(f"🚦 [STREAM] Model A: {intent_a} ({score_a:.2%})")

        await update_pipeline_step_async(pipeline_event, "model_a", "completed", {"intent": intent_a, "confidence": round(score_a, 4)})
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'model_a', 'status': 'completed', 'details': {'intent': intent_a, 'confidence': round(score_a, 4)}})}\n\n"

        # --- STEP 3: PubMed Bypass Check ---
        await update_pipeline_step_async(pipeline_event, "pubmed_bypass", "running")
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'pubmed_bypass', 'status': 'running'})}\n\n"

        research_keywords = ["research", "study", "trial", "literature", "pubmed", "evidence"]
        if any(word in query_lower for word in research_keywords):
            final_intent = "research"
            await update_pipeline_step_async(pipeline_event, "pubmed_bypass", "completed", {"triggered": True})
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'pubmed_bypass', 'status': 'completed', 'details': {'triggered': True}})}\n\n"
        else:
            final_intent = intent_a
            await update_pipeline_step_async(pipeline_event, "pubmed_bypass", "skipped")
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'pubmed_bypass', 'status': 'skipped'})}\n\n"

        # --- STEP 4: Model B Specialist ---
        if final_intent == "medical_action":
            await update_pipeline_step_async(pipeline_event, "model_b", "running")
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'model_b', 'status': 'running'})}\n\n"

            res_b = model_b(user_query)[0]
            final_intent = res_b['label']
            print(f"🩺 [STREAM] Model B: {final_intent}")

            await update_pipeline_step_async(pipeline_event, "model_b", "completed", {"intent": final_intent})
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'model_b', 'status': 'completed', 'details': {'intent': final_intent}})}\n\n"
        else:
            await update_pipeline_step_async(pipeline_event, "model_b", "skipped")
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'model_b', 'status': 'skipped'})}\n\n"

        # --- STEP 5: Entity Classification ---
        entity_type = None
        if final_intent in ["definition", "risks", "symptoms", "causes", "prevention"]:
            await update_pipeline_step_async(pipeline_event, "entity_class", "running")
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'entity_class', 'status': 'running'})}\n\n"

            entity_prompt = f"""Classify what type of medical entity this query is primarily asking about.

RULES:
- DRUG: medications, pills, prescriptions, supplements, vaccines
- CONDITION: diseases, disorders, syndromes, symptoms, infections
- GENERAL: lifestyle, general health advice, or unclear

Query: "{user_query}"

Output EXACTLY one word: DRUG, CONDITION, or GENERAL"""

            try:
                entity_response = llm_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": entity_prompt}],
                    temperature=0.0,
                    max_tokens=10
                )
                entity_type = entity_response.choices[0].message.content.strip().upper()
                await update_pipeline_step_async(pipeline_event, "entity_class", "completed", {"entity_type": entity_type})
                yield f"data: {json.dumps({'type': 'pipeline', 'step': 'entity_class', 'status': 'completed', 'details': {'entity_type': entity_type}})}\n\n"
            except:
                entity_type = "GENERAL"
                await update_pipeline_step_async(pipeline_event, "entity_class", "completed", {"entity_type": "GENERAL", "fallback": True})
                yield f"data: {json.dumps({'type': 'pipeline', 'step': 'entity_class', 'status': 'completed', 'details': {'entity_type': 'GENERAL'}})}\n\n"
        else:
            await update_pipeline_step_async(pipeline_event, "entity_class", "skipped")
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'entity_class', 'status': 'skipped'})}\n\n"

        # Database mapping
        selected_db, source_tag = general_retrieval_source()

        if final_intent == "treatment":
            selected_db = "drug"
            source_tag = "OFFICIAL DRUG AUTHORITY (FDA)"
        elif final_intent == "research":
            selected_db = "pubmed"
            source_tag = "ACADEMIC LITERATURE (PubMed QA)"
        elif final_intent == "other":
            pipeline_event["completed"] = True
            response_time = int((time.time() - start_time) * 1000)
            track_analytics({"query": original_query, "status": "rejected", "intent": "other", "response_time_ms": response_time})

            yield f"data: {json.dumps({'type': 'metadata', 'status': 'rejected', 'model_a_intent': 'other'})}\n\n"
            yield f"data: {json.dumps({'type': 'content', 'content': 'I am unable to process this request as it falls outside my current clinical scope.'})}\n\n"
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'complete', 'response_time_ms': response_time})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            return
        elif entity_type == "DRUG":
            selected_db = "drug"
            source_tag = "OFFICIAL DRUG AUTHORITY (FDA)"
        elif entity_type == "CONDITION":
            selected_db = "condition"
            source_tag = "OFFICIAL CONDITION AUTHORITY (NIH)"

        final_db = selected_db
        final_entity = entity_type

        if selected_db not in indices:
            pipeline_event["completed"] = True
            response_time = int((time.time() - start_time) * 1000)
            track_analytics({"query": original_query, "status": "error", "response_time_ms": response_time})

            yield f"data: {json.dumps({'type': 'metadata', 'status': 'error', 'reason': 'missing_database_index'})}\n\n"
            yield f"data: {json.dumps({'type': 'content', 'content': f'I apologize, but my connection to the {source_tag} is currently offline.'})}\n\n"
            yield f"data: {json.dumps({'type': 'pipeline', 'step': 'complete', 'response_time_ms': response_time})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            return

        # --- STEP 6: RETRIEVAL ---
        await update_pipeline_step_async(pipeline_event, "retrieval", "running")
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'retrieval', 'status': 'running', 'details': {'database': selected_db}})}\n\n"

        print(f"📂 [STREAM] Searching {selected_db.upper()} (hybrid)...")
        k = 2 if selected_db in ["drug", "condition", "pubmed"] else 3
        retrieved_texts = hybrid_search(user_query, selected_db, k=k)
        context_string = numbered_context(retrieved_texts)

        await update_pipeline_step_async(pipeline_event, "retrieval", "completed", {"database": selected_db, "docs_retrieved": len(retrieved_texts)})
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'retrieval', 'status': 'completed', 'details': {'database': selected_db, 'docs_retrieved': len(retrieved_texts)}})}\n\n"

        # Send metadata first
        metadata = {
            "type": "metadata",
            "status": "success",
            "original_query": original_query,
            "rewritten_query": rewritten_query,
            "llm_judge_filter": judge_output,
            "model_a_intent": intent_a,
            "model_a_confidence": round(score_a, 4),
            "final_derived_intent": final_intent,
            "entity_type": entity_type,
            "database_used": selected_db,
            "source_tag": source_tag,
            "citations": citations_for(retrieved_texts, selected_db),
            "suggested_questions": suggested_questions(selected_db, original_query),
            "retrieved_context": retrieved_texts
        }
        yield f"data: {json.dumps(metadata)}\n\n"

        # --- STEP 7-8: STREAMING LLM GENERATION ---
        await update_pipeline_step_async(pipeline_event, "generation", "running")
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'generation', 'status': 'running'})}\n\n"

        recent_history = request.history[-10:]
        history_block = ""
        if recent_history:
            turns = [f"{'User' if msg.role == 'user' else 'Assistant'}: {msg.content}" for msg in recent_history]
            history_block = "CONVERSATION HISTORY:\n" + "\n".join(turns) + "\n\n"

        llm_prompt = f"""
You are MediAssist, an AI clinical assistant. Answer the user's question using ONLY the provided context.
If the conversation history is provided, use it only to understand references, not as medical evidence.
Cite supporting retrieved excerpts with [1], [2], etc. Use only provided numbers. Cite each factual paragraph. If the excerpts do not support an answer, say so. Never invent a reference.

SOURCE RELIABILITY TAG: [{source_tag}]
- Retrieved material may be incomplete or outdated. Do not present it as infallible or give personalized diagnosis or dosing.
- If the tag says "ACADEMIC LITERATURE", summarize the clinical findings neutrally.
- If the tag says "SEMANTIC LAYER", treat context as conversational guidance; include medical disclaimers.

{history_block}USER QUESTION: {user_query}

RETRIEVED CONTEXT:
{context_string}
"""

        print("🤖 [STREAM] Streaming response...")
        try:
            stream = llm_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": llm_prompt}],
                temperature=0.0,
                max_tokens=300,
                stream=True
            )

            for chunk in stream:
                if chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    yield f"data: {json.dumps({'type': 'content', 'content': content})}\n\n"
        except Exception as e:
            print(f"⚠️ [STREAM] LLM Error: {e}")
            yield f"data: {json.dumps({'type': 'error', 'message': 'The answer could not be completed. Please try again.'})}\n\n"
            return

        # Complete pipeline tracking
        await update_pipeline_step_async(pipeline_event, "generation", "completed")
        pipeline_event["completed"] = True
        response_time = int((time.time() - start_time) * 1000)

        # Track analytics
        track_analytics({
            "query": original_query,
            "status": "success",
            "intent": final_intent,
            "database": final_db,
            "entity_type": final_entity,
            "response_time_ms": response_time
        })

        # Final broadcast to dashboard
        await broadcast_to_dashboard({
            "type": "pipeline_complete",
            "event": pipeline_event,
            "response_time_ms": response_time
        })

        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'generation', 'status': 'completed'})}\n\n"
        yield f"data: {json.dumps({'type': 'pipeline', 'step': 'complete', 'response_time_ms': response_time})}\n\n"
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.post('/transcribe')
async def transcribe(request: Request):
    media_type = request.headers.get('content-type', '').split(';')[0]
    extensions = {'audio/mp4': 'm4a', 'audio/m4a': 'm4a', 'audio/wav': 'wav', 'audio/webm': 'webm', 'audio/mpeg': 'mp3'}
    if media_type not in extensions:
        raise HTTPException(415, 'Unsupported audio format')
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 10 * 1024 * 1024:
            raise HTTPException(413, 'Recording exceeds the 10 MB limit')
    if len(data) < 100:
        raise HTTPException(400, 'Recording is empty or too short')
    try:
        result = await asyncio.to_thread(
            llm_client.with_options(timeout=45, max_retries=0).audio.transcriptions.create,
            model=os.getenv('TRANSCRIPTION_MODEL', 'gpt-transcribe'),
            file=('recording.' + extensions[media_type], bytes(data), media_type),
        )
        text = result.text.strip()
        if not text:
            raise HTTPException(422, 'No speech detected. Please try again.')
        return {'text': text[:2000]}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, 'Transcription is unavailable. You can type your question instead.')

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
