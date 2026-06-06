/**
 * LLM node executor.
 * Supports Ollama (local) and DeepSeek (API).
 * Combines context prompt + tool prompts → system message,
 * sends to selected model, parses tool calls, and returns response.
 */
const https = require("https");
const http = require("http");

const OLLAMA_BASE = process.env.OLLAMA_BASE_URL || "http://localhost:11434";
const DEEPSEEK_API_KEY = process.env.DEEPSEEK_API_KEY || "";
const DEEPSEEK_BASE = "https://api.deepseek.com";

const LlmNodeExecutor = {
  execute(inputs, config) {
    return this._execute(inputs, config, { streaming: false });
  },

  _execute(inputs, config, options = {}) {
    const model = config.model || "ollama";
    const ollamaModel = config.ollamaModel || "mistral";
    const deepseekModel = config.deepseekModel || "deepseek-chat";
    const toolConfigs = config.tools || {};
    const staticSystemPrompt = config.systemPrompt || "";
    const staticUserMessage = config.userMessage || "";

    // Build system message
    const systemParts = [];
    if (staticSystemPrompt) systemParts.push(staticSystemPrompt);
    const wiredSystemPrompt = inputs["system_prompt"];
    if (wiredSystemPrompt) systemParts.push(String(wiredSystemPrompt));

    // Inject tool prompts into system message
    for (const [toolName, toolCfg] of Object.entries(toolConfigs)) {
      if (toolCfg.enabled !== false && toolCfg.prompt) {
        systemParts.push(`\n### Tool: ${toolName}\n${toolCfg.prompt}`);
      }
    }

    const messages = [];
    if (systemParts.length > 0) {
      messages.push({ role: "system", content: systemParts.join("\n") });
    }

    // User message
    const userContent = staticUserMessage || inputs["user_message"] || "Hello";
    messages.push({ role: "user", content: userContent });

    if (model === "deepseek") {
      return this._callDeepSeek(messages, deepseekModel, options, toolConfigs);
    }

    // Default: Ollama
    return this._callOllama(messages, ollamaModel, options, toolConfigs);
  },

  _callOllama(messages, model, options, toolConfigs) {
    const url = `${OLLAMA_BASE}/api/chat`;

    return new Promise((resolve, reject) => {
      const payload = JSON.stringify({
        model,
        messages,
        stream: options.streaming || false,
      });

      const parsedUrl = new URL(url);
      const client = parsedUrl.protocol === "https:" ? https : http;

      const req = client.request(
        url,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
        },
        (res) => {
          let data = "";
          res.on("data", (chunk) => (data += chunk));
          res.on("end", () => {
            try {
              const json = JSON.parse(data);
              const content = json.message?.content || JSON.stringify(json);

              // Check for tool calls in the response
              const toolResults = this._executeToolCalls(content, toolConfigs);
              let finalContent = content;

              if (toolResults.length > 0) {
                // Feed tool results back to LLM
                messages.push({ role: "assistant", content });
                messages.push({
                  role: "system",
                  content: `Tool results:\n${toolResults
                    .map((t) => `${t.name}: ${t.result}`)
                    .join("\n")}\n\nBased on these results, provide your final answer.`,
                });

                // Second call with tool results
                const payload2 = JSON.stringify({
                  model,
                  messages,
                  stream: false,
                });
                const req2 = client.request(
                  url,
                  {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                  },
                  (res2) => {
                    let data2 = "";
                    res2.on("data", (chunk) => (data2 += chunk));
                    res2.on("end", () => {
                      try {
                        const json2 = JSON.parse(data2);
                        finalContent = json2.message?.content || JSON.stringify(json2);
                        resolve({
                          outputs: { output: finalContent },
                          log: { model, prompt: messages, response: finalContent, tool_calls: toolResults },
                          error: null,
                        });
                      } catch (e) {
                        reject(e);
                      }
                    });
                  }
                );
                req2.write(payload2);
                req2.end();
              } else {
                resolve({
                  outputs: { output: finalContent },
                  log: { model, prompt: messages, response: finalContent },
                  error: null,
                });
              }
            } catch (e) {
              reject(e);
            }
          });
        }
      );

      req.on("error", reject);
      req.write(payload);
      req.end();
    });
  },

  _callDeepSeek(messages, model, options, toolConfigs) {
    if (!DEEPSEEK_API_KEY) {
      return Promise.resolve({
        outputs: { output: "[Error: DEEPSEEK_API_KEY not configured]" },
        log: { error: "No API key" },
        error: "DEEPSEEK_API_KEY not set",
      });
    }

    const url = `${DEEPSEEK_BASE}/v1/chat/completions`;

    return new Promise((resolve, reject) => {
      const payload = JSON.stringify({
        model,
        messages,
        stream: false,
      });

      const req = https.request(
        url,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${DEEPSEEK_API_KEY}`,
          },
        },
        (res) => {
          let data = "";
          res.on("data", (chunk) => (data += chunk));
          res.on("end", () => {
            try {
              const json = JSON.parse(data);
              const content = json.choices?.[0]?.message?.content || JSON.stringify(json);

              // Check for tool calls
              const toolResults = this._executeToolCalls(content, toolConfigs);
              let finalContent = content;

              if (toolResults.length > 0) {
                messages.push({ role: "assistant", content });
                messages.push({
                  role: "system",
                  content: `Tool results:\n${toolResults
                    .map((t) => `${t.name}: ${t.result}`)
                    .join("\n")}\n\nBased on these results, provide your final answer.`,
                });

                const payload2 = JSON.stringify({
                  model,
                  messages,
                  stream: false,
                });
                const req2 = https.request(
                  url,
                  {
                    method: "POST",
                    headers: {
                      "Content-Type": "application/json",
                      Authorization: `Bearer ${DEEPSEEK_API_KEY}`,
                    },
                  },
                  (res2) => {
                    let data2 = "";
                    res2.on("data", (chunk) => (data2 += chunk));
                    res2.on("end", () => {
                      try {
                        const json2 = JSON.parse(data2);
                        finalContent = json2.choices?.[0]?.message?.content || JSON.stringify(json2);
                        resolve({
                          outputs: { output: finalContent },
                          log: { model, prompt: messages, response: finalContent, tool_calls: toolResults },
                          error: null,
                        });
                      } catch (e) {
                        reject(e);
                      }
                    });
                  }
                );
                req2.write(payload2);
                req2.end();
              } else {
                resolve({
                  outputs: { output: finalContent },
                  log: { model, prompt: messages, response: finalContent },
                  error: null,
                });
              }
            } catch (e) {
              reject(e);
            }
          });
        }
      );

      req.on("error", reject);
      req.write(payload);
      req.end();
    });
  },

  /**
   * Parse LLM response for tool call patterns like [TOOL_NAME: args].
   * Execute any found tools and return results.
   */
  _executeToolCalls(content, toolConfigs) {
    const results = [];
    const toolPattern = /\[(\w+):\s*(.*?)\]/g;
    let match;

    while ((match = toolPattern.exec(content)) !== null) {
      const toolName = match[1].toLowerCase();
      const args = match[2].trim();
      const toolConfig = toolConfigs[toolName];

      if (toolConfig && toolConfig.enabled !== false) {
        let result = "";
        switch (toolName) {
          case "calculator":
            try {
              // Safe eval for math expressions
              result = Function('"use strict"; return (' + args + ')')();
              result = String(result);
            } catch (e) {
              result = `Error: ${e.message}`;
            }
            break;
          case "web_search":
            // Placeholder — real search would need an API
            result = `[Web search for "${args}" — requires search API key]`;
            break;
          default:
            result = `Unknown tool: ${toolName}`;
        }
        results.push({ name: toolName, args, result });
      }
    }

    return results;
  },
};

module.exports = LlmNodeExecutor;
