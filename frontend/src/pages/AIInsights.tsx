import { useState, useEffect, useRef } from 'react'
import { Send, Sparkles, User, Bot } from 'lucide-react'
import Button from '../components/ui/Button'
import Card from '../components/ui/Card'
import Loading from '../components/ui/Loading'
import { getAIRecommendation } from '../services/api'
import type { AIRecommendationRequest, AIRecommendationResponse } from '../services/api.types'

interface Message {
  role: 'user' | 'assistant'
  content: string
  data?: AIRecommendationResponse
}

const suggestedQuestions = [
  'Why is Machine M004 at risk?',
  'Which production line is most critical?',
  'What is the expected financial impact?',
  'What preventive action should we take?',
  'Which customer orders may be delayed?',
]

export default function AIInsights() {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: 'assistant',
      content: 'Hello! I\'m PlantPulse Copilot, your AI assistant for manufacturing disruption prediction. Ask me anything about your production risks, machine health, or business impact.',
    },
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  const handleSend = async () => {
    if (!input.trim()) return

    const userMessage: Message = { role: 'user', content: input }
    setMessages(prev => [...prev, userMessage])
    setInput('')
    setLoading(true)

    try {
      const response = await getAIRecommendation({ query: input })
      const assistantMessage: Message = {
        role: 'assistant',
        content: response.answer,
        data: response,
      }
      setMessages(prev => [...prev, assistantMessage])
    } catch (error) {
      console.error('Error getting AI recommendation:', error)
      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          content: 'Sorry, I encountered an error processing your request. Please try again.',
        },
      ])
    } finally {
      setLoading(false)
    }
  }

  const handleSuggestedQuestion = (question: string) => {
    setInput(question)
  }

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="h-[calc(100vh-8rem)] flex flex-col">
      {/* Header */}
      <div className="flex items-center gap-3 mb-6">
        <div className="p-2 bg-cyan-500/10 rounded-lg">
          <Sparkles className="w-6 h-6 text-cyan-400" />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-white">PlantPulse Copilot</h1>
          <p className="text-gray-400 text-sm">AI-powered insights and recommendations</p>
        </div>
      </div>

      {/* Chat Container */}
      <Card className="flex-1 flex flex-col overflow-hidden">
        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6 scrollbar-thin">
          {messages.map((message, index) => (
            <div key={index} className={`flex gap-3 ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              {message.role === 'assistant' && (
                <div className="flex-shrink-0 w-8 h-8 bg-cyan-500/10 rounded-full flex items-center justify-center">
                  <Bot className="w-5 h-5 text-cyan-400" />
                </div>
              )}
              <div className={`max-w-2xl ${message.role === 'user' ? 'bg-cyan-500' : 'bg-navy-800'} rounded-2xl px-4 py-3`}>
                <p className={`text-sm ${message.role === 'user' ? 'text-white' : 'text-gray-200'}`}>
                  {message.content}
                </p>
                {message.data && (
                  <div className="mt-4 space-y-3 pt-4 border-t border-navy-700">
                    {message.data.contributingFactors && message.data.contributingFactors.length > 0 && (
                      <div>
                        <p className="text-xs font-medium text-cyan-400 mb-2">Contributing Factors</p>
                        <ul className="space-y-1">
                          {message.data.contributingFactors.map((factor, idx) => (
                            <li key={idx} className="text-xs text-gray-300 flex items-start gap-2">
                              <span className="text-cyan-400 mt-0.5">•</span>
                              {factor}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {message.data.recommendations && message.data.recommendations.length > 0 && (
                      <div>
                        <p className="text-xs font-medium text-cyan-400 mb-2">Recommendations</p>
                        <ul className="space-y-1">
                          {message.data.recommendations.map((rec, idx) => (
                            <li key={idx} className="text-xs text-gray-300 flex items-start gap-2">
                              <span className="text-cyan-400 mt-0.5">{idx + 1}.</span>
                              {rec}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {message.data.impactSummary && (
                      <div className="p-3 bg-navy-900 rounded-lg">
                        <p className="text-xs font-medium text-gray-300 mb-1">Impact Summary</p>
                        <p className="text-xs text-gray-400">{message.data.impactSummary}</p>
                      </div>
                    )}
                    {message.data.confidence && (
                      <div className="flex items-center gap-2">
                        <div className="flex-1 h-2 bg-navy-900 rounded-full overflow-hidden">
                          <div 
                            className="h-full bg-cyan-500 rounded-full transition-all"
                            style={{ width: `${message.data.confidence * 100}%` }}
                          />
                        </div>
                        <span className="text-xs text-gray-400">{Math.round(message.data.confidence * 100)}% confidence</span>
                      </div>
                    )}
                  </div>
                )}
              </div>
              {message.role === 'user' && (
                <div className="flex-shrink-0 w-8 h-8 bg-navy-700 rounded-full flex items-center justify-center">
                  <User className="w-5 h-5 text-gray-300" />
                </div>
              )}
            </div>
          ))}
          {loading && (
            <div className="flex gap-3 justify-start">
              <div className="flex-shrink-0 w-8 h-8 bg-cyan-500/10 rounded-full flex items-center justify-center">
                <Bot className="w-5 h-5 text-cyan-400" />
              </div>
              <div className="bg-navy-800 rounded-2xl px-4 py-3">
                <div className="flex gap-1">
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                  <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                </div>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Suggested Questions */}
        {messages.length === 1 && (
          <div className="px-6 pb-4">
            <p className="text-xs text-gray-400 mb-3">Suggested questions:</p>
            <div className="flex flex-wrap gap-2">
              {suggestedQuestions.map((question) => (
                <button
                  key={question}
                  onClick={() => handleSuggestedQuestion(question)}
                  className="px-3 py-1.5 bg-navy-800 border border-navy-700 rounded-full text-xs text-gray-300 hover:bg-navy-700 hover:text-white transition-colors"
                >
                  {question}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Input */}
        <div className="p-4 border-t border-navy-700">
          <div className="flex gap-3">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyPress={handleKeyPress}
              placeholder="Ask about production risks, machine health, or business impact..."
              className="flex-1 px-4 py-3 bg-navy-800 border border-navy-700 rounded-lg text-white text-sm placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-cyan-500"
              disabled={loading}
            />
            <Button
              onClick={handleSend}
              disabled={loading || !input.trim()}
              className="px-4"
            >
              <Send className="w-4 h-4" />
            </Button>
          </div>
        </div>
      </Card>
    </div>
  )
}
