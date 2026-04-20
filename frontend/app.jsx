const { useState, useEffect, useRef, useCallback } = React;

function App() {
    const [messages, setMessages] = useState([]);
    const [input, setInput] = useState('');
    const [ws, setWs] = useState(null);
    const [connected, setConnected] = useState(false);
    const [phase, setPhase] = useState('idle');
    const [plan, setPlan] = useState(null);
    const [previewUrl, setPreviewUrl] = useState('');
    const [projects, setProjects] = useState([]);
    const [currentProject, setCurrentProject] = useState(null);
    const [isLoadingProject, setIsLoadingProject] = useState(false);
    
    const messagesEndRef = useRef(null);

    // Auto-scroll to bottom of chat
    const scrollToBottom = () => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    };

    useEffect(() => {
        scrollToBottom();
    }, [messages]);

    useEffect(() => {
        // Fetch projects on load
        fetch('/api/projects')
            .then(res => res.json())
            .then(data => setProjects(data.projects || []))
            .catch(err => console.error("Failed to load projects", err));
    }, []);

    // Sync chat state to backend — ONLY when not in the middle of loading a project
    useEffect(() => {
        if (!currentProject || isLoadingProject) return;
        if (messages.length === 0 && phase === 'idle') return;
        
        fetch(`/api/projects/${currentProject}/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ messages, phase, plan })
        }).catch(err => console.error("Failed to sync chat", err));
    }, [messages, phase, plan, currentProject, isLoadingProject]);

    const connectWebSocket = (projectName = null) => {
        if (ws) {
            ws.close();
            setWs(null);
        }
        
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        let wsUrl = `${protocol}//${window.location.host}/ws`;
        if (projectName) {
            wsUrl += `?project=${encodeURIComponent(projectName)}`;
        }
        
        const socket = new WebSocket(wsUrl);
        
        socket.onopen = () => {
            setConnected(true);
            console.log("Connected to Lovable Clone server");
        };
        
        socket.onmessage = (event) => {
            const data = JSON.parse(event.data);
            console.log("WS Event:", data);
            
            if (data.type === 'system_message') {
                setMessages(prev => [...prev, { id: Date.now(), role: 'system', content: data.message }]);
            } else if (data.type === 'agent_activity') {
                setMessages(prev => [...prev, { id: Date.now(), role: 'agent', type: 'activity', content: data.message }]);
            } else if (data.type === 'tool_call') {
                const argsStr = JSON.stringify(data.args);
                let content = `🔧 Tool Call: ${data.tool}`;
                if (data.tool === 'write_file') content = `✏️ Writing: ${data.args.path}`;
                if (data.tool === 'read_file') content = `📖 Reading: ${data.args.path}`;
                if (data.tool === 'terminal') content = `💻 $ ${data.args.command}`;
                if (data.tool === 'repo_map') content = `🗺️ Analyzing Project Structure`;
                
                setMessages(prev => [...prev, { id: Date.now(), role: 'agent', type: 'tool', content }]);
            } else if (data.type === 'agent_message') {
                setMessages(prev => [...prev, { id: Date.now(), role: 'agent', type: 'message', content: data.text }]);
            } else if (data.type === 'phase_change') {
                setPhase(data.phase);
                if (data.phase === 'coding' || data.phase === 'iterating') {
                    setPreviewUrl('/preview/');
                }
            } else if (data.type === 'plan_generated') {
                setPlan(data.plan);
                if (data.plan && data.plan.project_name) {
                    setCurrentProject(data.plan.project_name);
                    if (!projects.includes(data.plan.project_name)) {
                        setProjects(prev => [data.plan.project_name, ...prev]);
                    }
                }
            } else if (data.type === 'coding_finished') {
                setMessages(prev => [...prev, { id: Date.now(), role: 'system', content: data.message }]);
                // Give the dev server a few seconds to start, then force iframe refresh
                setPreviewUrl('');
                setTimeout(() => {
                    setPreviewUrl(`/preview/?t=${Date.now()}`);
                }, 5000);
                // Second refresh in case the first was too early
                setTimeout(() => {
                    setPreviewUrl(`/preview/?t=${Date.now()}`);
                }, 10000);
            } else if (data.type === 'error') {
                setMessages(prev => [...prev, { id: Date.now(), role: 'error', content: data.message }]);
            }
        };
        
        socket.onclose = () => {
            setConnected(false);
        };
        
        setWs(socket);
        
        return () => socket.close();
    };

    useEffect(() => {
        connectWebSocket();
        return () => {
            if (ws) ws.close();
        };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const loadProject = (projectName) => {
        // Guard: prevent the sync effect from firing during transition
        setIsLoadingProject(true);
        setCurrentProject(projectName);
        setMessages([]);
        setPlan(null);
        setPhase('idle');
        setPreviewUrl('');
        
        // Fetch history
        fetch(`/api/projects/${projectName}/chat`)
            .then(res => res.json())
            .then(data => {
                const filteredMessages = (data.messages || []).filter(
                    m => !m.content?.includes("Connection lost")
                );
                setMessages(filteredMessages);
                setPhase(data.phase || 'idle');
                setPlan(data.plan || null);

                // Show preview if the project was previously built
                if (data.phase === 'coding' || data.phase === 'iterating' || data.plan) {
                    // Delay preview slightly to give dev server time to start
                    setTimeout(() => setPreviewUrl('/preview/'), 3000);
                }

                // Reconnect WS with project context — this triggers init_from_project on the backend
                connectWebSocket(projectName);

                // Allow sync effect to fire again
                setTimeout(() => setIsLoadingProject(false), 2000);
            })
            .catch(err => {
                console.error("Failed to load project chat", err);
                setIsLoadingProject(false);
            });
    };

    const startNewProject = () => {
        setIsLoadingProject(true);
        setCurrentProject(null);
        setMessages([]);
        setPlan(null);
        setPhase('idle');
        setPreviewUrl('');
        connectWebSocket();
        setTimeout(() => setIsLoadingProject(false), 1000);
    };

    const sendMessage = (e) => {
        e.preventDefault();
        if (!input.trim() || !ws) return;
        
        ws.send(input);
        setMessages(prev => [...prev, { id: Date.now(), role: 'user', content: input }]);
        setInput('');
    };
    
    const sendApproval = (status) => {
        if (!ws) return;
        const msg = status === 'approve' ? 'yes' : 'no';
        ws.send(msg);
        setMessages(prev => [...prev, { id: Date.now(), role: 'user', content: `[Plan ${status === 'approve' ? 'Approved' : 'Rejected'}]` }]);
        if (status === 'no') setPlan(null);
    };

    const stopGeneration = () => {
        if (!ws) return;
        ws.send('/stop');
    };

    const isGenerating = phase === 'planning' || phase === 'coding';

    return (
        <div className="flex h-screen w-full bg-gray-50 overflow-hidden">
            {/* Sidebar: Projects */}
            <div className="w-64 border-r border-gray-200 bg-gray-100 flex flex-col z-20 shrink-0">
                <div className="p-4 border-b border-gray-200">
                    <button 
                        onClick={startNewProject}
                        className="w-full bg-brand-600 text-white font-medium py-2 px-4 rounded-lg hover:bg-brand-700 transition flex items-center justify-center gap-2 shadow-sm"
                    >
                        <i className="fa-solid fa-plus"></i> New Project
                    </button>
                </div>
                <div className="flex-1 overflow-y-auto p-4 space-y-2">
                    <div className="text-xs font-bold text-gray-500 uppercase tracking-wider mb-3">Past Projects</div>
                    {projects.map(p => (
                        <button 
                            key={p} 
                            onClick={() => loadProject(p)}
                            className={`w-full text-left px-3 py-2 rounded-lg text-sm transition truncate ${currentProject === p ? 'bg-brand-100 text-brand-700 font-medium' : 'hover:bg-gray-200 text-gray-700'}`}
                        >
                            <i className="fa-solid fa-folder-open mr-2 opacity-70"></i> {p}
                        </button>
                    ))}
                    {projects.length === 0 && (
                        <div className="text-sm text-gray-400 italic">No projects yet</div>
                    )}
                </div>
            </div>

            {/* Middle Panel: Chat & Activity */}
            <div className="flex-1 min-w-[350px] border-r border-gray-200 bg-white flex flex-col shadow-lg z-10 relative" style={{maxWidth: '480px'}}>
                <div className="px-6 py-4 border-b border-gray-200 flex justify-between items-center bg-white">
                    <h1 className="text-xl font-bold flex items-center gap-2 truncate">
                        <i className="fa-solid fa-code text-brand-600"></i> 
                        {currentProject || 'Lovable Clone'}
                    </h1>
                    <div className={`flex items-center gap-2 text-sm font-medium px-3 py-1 rounded-full shrink-0 ${connected ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>
                        <div className={`w-2 h-2 rounded-full ${connected ? 'bg-green-500 animate-pulse' : 'bg-red-500'}`}></div>
                        {connected ? 'Connected' : 'Offline'}
                    </div>
                </div>
                
                {/* Phase Indicator */}
                <div className="px-6 py-2 bg-gray-50 border-b border-gray-200 flex gap-1">
                    {['idle', 'planning', 'awaiting_approval', 'coding', 'iterating'].map(p => (
                        <div key={p} className={`flex-1 h-1.5 rounded-full transition-all ${phase === p ? 'bg-brand-500' : phase === 'iterating' && p === 'coding' ? 'bg-brand-300' : 'bg-gray-200'}`}></div>
                    ))}
                </div>

                <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4 custom-scrollbar bg-gray-50/50">
                    {messages.map((msg) => (
                        <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                            <div className={`max-w-[85%] rounded-2xl px-4 py-3 shadow-sm ${
                                msg.role === 'user' ? 'bg-brand-600 text-white rounded-br-none' : 
                                msg.role === 'error' ? 'bg-red-100 text-red-800 border border-red-200' :
                                msg.type === 'tool' ? 'bg-gray-100 text-gray-600 text-sm font-mono border border-gray-200' :
                                msg.type === 'activity' ? 'bg-blue-50 text-blue-800 text-sm italic' :
                                'bg-white border border-gray-200 text-gray-800 rounded-bl-none'
                            }`}>
                                {msg.role === 'user' && <div className="text-xs opacity-75 mb-1 text-right">You</div>}
                                {msg.role !== 'user' && msg.type === 'message' && <div className="text-xs font-bold text-gray-500 mb-1"><i className="fa-solid fa-robot mr-1"></i> Agent</div>}
                                
                                <div className="whitespace-pre-wrap">{msg.content}</div>
                            </div>
                        </div>
                    ))}
                    
                    {/* Plan Viewer */}
                    {plan && phase === 'awaiting_approval' && (
                        <div className="bg-white border border-brand-200 rounded-xl overflow-hidden shadow-sm mt-4">
                            <div className="bg-brand-50 px-4 py-3 border-b border-brand-100 flex items-center justify-between">
                                <h3 className="font-bold text-brand-900"><i className="fa-solid fa-clipboard-list mr-2"></i>Project Plan</h3>
                                <span className="text-xs bg-brand-200 text-brand-800 px-2 py-1 rounded font-mono">{plan.project_name}</span>
                            </div>
                            <div className="p-4 text-sm max-h-64 overflow-y-auto custom-scrollbar">
                                <p className="mb-3 text-gray-700">{plan.description}</p>
                                <div className="mb-3">
                                    <span className="font-semibold text-gray-900 block mb-1">Stack:</span>
                                    <div className="flex flex-wrap gap-1">
                                        {plan.tech_stack?.map(tech => (
                                            <span key={tech} className="bg-gray-100 px-2 py-0.5 rounded text-xs text-gray-600 border border-gray-200">{tech}</span>
                                        ))}
                                    </div>
                                </div>
                                <div>
                                    <span className="font-semibold text-gray-900 block mb-1">Files to Generate ({plan.implementation_order?.length || 0}):</span>
                                    <ul className="list-disc pl-4 text-gray-600 space-y-1">
                                        {plan.implementation_order?.map(file => <li key={file} className="font-mono text-xs">{file}</li>)}
                                    </ul>
                                </div>
                            </div>
                            <div className="bg-gray-50 px-4 py-3 border-t border-gray-200 flex gap-2">
                                <button onClick={() => sendApproval('approve')} className="flex-1 bg-brand-600 text-white font-medium py-2 rounded-lg hover:bg-brand-700 transition flex justify-center items-center gap-2">
                                    <i className="fa-solid fa-check"></i> Approve & Build
                                </button>
                                <button onClick={() => sendApproval('reject')} className="px-4 bg-white border border-gray-300 text-gray-700 font-medium py-2 rounded-lg hover:bg-gray-50 transition">
                                    Reject
                                </button>
                            </div>
                        </div>
                    )}
                    
                    <div ref={messagesEndRef} />
                </div>

                {/* Input Area */}
                <div className="p-4 bg-white border-t border-gray-200">
                    {isGenerating && (
                        <div className="mb-3 flex justify-center">
                            <button 
                                onClick={stopGeneration}
                                className="bg-red-100 text-red-600 border border-red-200 font-medium py-1.5 px-4 rounded-full text-sm hover:bg-red-200 transition flex items-center gap-2 shadow-sm animate-pulse"
                            >
                                <i className="fa-solid fa-stop"></i> Stop Generation
                            </button>
                        </div>
                    )}
                    <form onSubmit={sendMessage} className="relative">
                        <textarea 
                            value={input}
                            onChange={(e) => setInput(e.target.value)}
                            onKeyDown={(e) => {
                                if (e.key === 'Enter' && !e.shiftKey) {
                                    e.preventDefault();
                                    sendMessage(e);
                                }
                            }}
                            placeholder="What do you want to build?"
                            className="w-full resize-none border border-gray-300 rounded-xl pl-4 pr-12 py-3 focus:outline-none focus:ring-2 focus:ring-brand-500 focus:border-brand-500 custom-scrollbar"
                            rows="3"
                            disabled={!connected}
                        />
                        <button 
                            type="submit" 
                            disabled={!input.trim() || !connected}
                            className="absolute right-3 bottom-3 w-8 h-8 flex items-center justify-center bg-brand-600 text-white rounded-lg hover:bg-brand-700 disabled:opacity-50 disabled:cursor-not-allowed transition"
                        >
                            <i className="fa-solid fa-paper-plane text-sm"></i>
                        </button>
                    </form>
                    <div className="text-center mt-2 text-xs text-gray-400">
                        Press Enter to send, Shift+Enter for new line
                    </div>
                </div>
            </div>

            {/* Right Panel: Preview Area */}
            <div className="flex-1 bg-gray-100 flex flex-col relative overflow-hidden">
                <div className="h-12 bg-white border-b border-gray-200 flex items-center px-4 justify-between shrink-0">
                    <div className="flex items-center gap-4">
                        <div className="flex gap-1.5">
                            <div className="w-3 h-3 rounded-full bg-red-400"></div>
                            <div className="w-3 h-3 rounded-full bg-yellow-400"></div>
                            <div className="w-3 h-3 rounded-full bg-green-400"></div>
                        </div>
                        <div className="flex items-center gap-2 bg-gray-100 px-3 py-1 rounded-md text-sm text-gray-600 font-mono border border-gray-200" style={{width: '320px'}}>
                            <i className="fa-solid fa-lock text-xs text-gray-400"></i>
                            <span className="truncate">localhost:8000/preview/</span>
                        </div>
                    </div>
                    {previewUrl && (
                        <button 
                            onClick={() => setPreviewUrl('/preview/?t=' + Date.now())}
                            className="text-gray-500 hover:text-gray-800 transition"
                            title="Refresh Preview"
                        >
                            <i className="fa-solid fa-rotate-right"></i>
                        </button>
                    )}
                </div>
                
                <div className="flex-1 relative flex items-center justify-center p-4">
                    {previewUrl ? (
                        <div className="w-full h-full bg-white rounded-lg shadow-xl overflow-hidden border border-gray-200 relative">
                            <iframe 
                                src={previewUrl} 
                                className="w-full h-full border-none bg-white"
                                title="App Preview"
                                key={previewUrl}
                            ></iframe>
                        </div>
                    ) : (
                        <div className="text-center space-y-4">
                            <div className="w-24 h-24 bg-gray-200 rounded-2xl mx-auto flex items-center justify-center text-gray-400">
                                <i className="fa-solid fa-window-maximize text-4xl"></i>
                            </div>
                            <h2 className="text-xl font-medium text-gray-600">Preview will appear here</h2>
                            <p className="text-gray-400 text-sm max-w-sm">
                                Describe an app in the chat. Once the plan is approved, the AI will build it and it will launch automatically.
                            </p>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
}

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(<App />);
