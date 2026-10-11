import { useState } from "react";
import axios from "axios";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import API_BASE_URL from "../services/api";

function Chat() {
    const [question, setQuestion] = useState("");
    const [messages, setMessages] = useState([]);
    const [loading, setLoading] = useState(false);
    const [language, setLanguage] = useState("English");

    async function handleSubmit(event) {
        event.preventDefault();

        const userQuestion = question.trim();

        if (!userQuestion || loading) return;

        setMessages((prev) => [
            ...prev,
            { type: "user", text: userQuestion },
        ]);

        setQuestion("");
        setLoading(true);

        try {
            const savedProfile = localStorage.getItem("yojanaProfile");

            if (!savedProfile) {
                setMessages((prev) => [
                    ...prev,
                    {
                        type: "assistant",
                        text: "Please set up your profile first to receive personalized government scheme information.",
                    },
                ]);
                return;
            }

            const profile = JSON.parse(savedProfile);

            const response = await axios.post(
                `${API_BASE_URL}/api/ask`,
                {
                    profile: profile,
                    question: userQuestion,
                    language: language,
                },
                {
                    timeout: 120000,
                }
            );

            const answer = response.data?.answer;

            setMessages((prev) => [
                ...prev,
                {
                    type: "assistant",
                    text:
                        typeof answer === "string" && answer.trim()
                            ? answer
                            : "Sorry, no answer was returned. Please try again.",
                },
            ]);
        } catch (error) {
            console.error("Yojana Mitra error:", error);

            let message =
                "Sorry, I couldn't get an answer. Please try again.";

            if (error.code === "ECONNABORTED") {
                message = "The request timed out. Please try again.";
            } else if (error.response) {
                console.error(
                    "Backend error:",
                    error.response.status,
                    error.response.data
                );
            }

            setMessages((prev) => [
                ...prev,
                { type: "assistant", text: message },
            ]);
        } finally {
            setLoading(false);
        }
    }

    return (
        <div className="chat-page">
            <div className="chat-heading">
                <p className="small-title">YOJANA MITRA ASSISTANT</p>
                <h1>Ask Yojana Mitra</h1>
                <p>
                    Ask about government schemes, eligibility, benefits
                    and applications.
                </p>
            </div>

            <div className="chat-box">
                <div className="chat-language">
                    <label htmlFor="chat-language">
                        Response Language
                    </label>

                    <select
                        id="chat-language"
                        value={language}
                        onChange={(event) =>
                            setLanguage(event.target.value)
                        }
                    >
                        <option value="English">English</option>
                        <option value="Hindi">Hindi</option>
                        <option value="Telugu">Telugu</option>
                        <option value="Tamil">Tamil</option>
                        <option value="Kannada">Kannada</option>
                        <option value="Malayalam">Malayalam</option>
                        <option value="Marathi">Marathi</option>
                        <option value="Gujarati">Gujarati</option>
                        <option value="Bengali">Bengali</option>
                        <option value="Odia">Odia</option>
                    </select>
                </div>

                <div className="messages">
                    {messages.length === 0 && (
                        <div className="welcome-message">
                            <h3>How can I help you?</h3>
                            <p>
                                Ask about government schemes, eligibility,
                                benefits or applications.
                            </p>
                            <p>
                                Response language: <strong>{language}</strong>
                            </p>
                        </div>
                    )}

                    {messages.map((message, index) => (
                        <div
                            key={index}
                            className={`message ${message.type}`}
                        >
                            {message.type === "assistant" ? (
                                <ReactMarkdown
                                    remarkPlugins={[remarkGfm]}
                                >
                                    {message.text || ""}
                                </ReactMarkdown>
                            ) : (
                                message.text
                            )}
                        </div>
                    ))}

                    {loading && (
                        <div className="message assistant">
                            Yojana Mitra is thinking...
                        </div>
                    )}
                </div>

                <form
                    className="chat-input"
                    onSubmit={handleSubmit}
                >
                    <input
                        type="text"
                        value={question}
                        onChange={(event) =>
                            setQuestion(event.target.value)
                        }
                        placeholder="Ask about a government scheme..."
                        disabled={loading}
                    />

                    <button
                        type="submit"
                        disabled={loading || !question.trim()}
                    >
                        {loading ? "Sending..." : "Send"}
                    </button>
                </form>
            </div>
        </div>
    );
}

export default Chat;