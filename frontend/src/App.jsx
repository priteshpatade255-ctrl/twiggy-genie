import { useEffect, useRef, useState } from 'react'
import './App.css'

const API_URL = 'https://twiggy-genie-backend-pvu6.onrender.com'

function App() {
  const [token, setToken] = useState(
    localStorage.getItem('twiggy_token') || ''
  )

 const [isSignup, setIsSignup] = useState(false)
 const [name, setName] = useState('')
 const [city, setCity] = useState('')
 const [address, setAddress] = useState('')
 const [email, setEmail] = useState('')
 const [password, setPassword] = useState('')

  const [messages, setMessages] = useState([])
  const [message, setMessage] = useState('')
  const [loadingChat, setLoadingChat] = useState(false)
  const [loginLoading, setLoginLoading] = useState(false)
  const [loginError, setLoginError] = useState('')

  const [cart, setCart] = useState({
    items: [],
    total: 0
  })

  const [cartLoading, setCartLoading] = useState(false)

  // NEW: Order approval states
  const [orderPreview, setOrderPreview] = useState(null)
  const [approvalLoading, setApprovalLoading] = useState(false)
  const [approvalMessage, setApprovalMessage] = useState('')
  const [placingOrder, setPlacingOrder] = useState(false)
  const [placedOrder, setPlacedOrder] = useState(null)
  const [trackingData, setTrackingData] = useState(null)
  const [trackingLoading, setTrackingLoading] = useState(false)
  const [trackingMessage, setTrackingMessage] = useState('')

  const messagesEndRef = useRef(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: 'smooth'
    })
  }, [messages])

  useEffect(() => {
  if (token) {
    fetchCart()
    fetchLatestOrder()
  }
}, [token])
  async function signup(event) {
  event.preventDefault()
  setLoginLoading(true)
  setLoginError('')

  try {
    const response = await fetch(`${API_URL}/api/auth/signup`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        name,
        email,
        password,
        city,
        address,
        diet: 'veg',
        default_budget: 500
      })
    })

    const data = await response.json()

    if (!response.ok) {
      throw new Error(data.detail || 'Signup failed')
    }

    localStorage.setItem('twiggy_token', data.token)
    setToken(data.token)
    setLoginError('')
  } catch (error) {
    setLoginError(error.message)
  } finally {
    setLoginLoading(false)
  }
}
  async function login(event) {
    event.preventDefault()
    setLoginLoading(true)
    setLoginError('')

    try {
      const response = await fetch(`${API_URL}/api/auth/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ email, password })
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Login failed')
      }

      localStorage.setItem('twiggy_token', data.token)
      setToken(data.token)

      setMessages([
        {
          role: 'assistant',
          text: 'Hello! Welcome to Twiggy Genie. What would you like to order today?',
          tool_trace: []
        }
      ])
    } catch (error) {
      setLoginError(error.message)
    } finally {
      setLoginLoading(false)
    }
  }

  function logout() {
    localStorage.removeItem('twiggy_token')
    setToken('')
    setMessages([])
    setOrderPreview(null)
    setCart({ items: [], total: 0 })
  }

  async function fetchCart() {
    if (!token) return

    setCartLoading(true)

    try {
      const response = await fetch(`${API_URL}/api/cart`, {
        headers: {
          Authorization: `Bearer ${token}`
        }
      })

      if (!response.ok) {
        throw new Error('Could not load cart')
      }

      const data = await response.json()

      setCart({
        items: data.items || [],
        total: data.total || 0
      })
    } catch (error) {
      console.error('Cart error:', error)
    } finally {
      setCartLoading(false)
    }
  }

  // Load latest order after login or page refresh
  async function fetchLatestOrder() {
    if (!token) return

    try {
      const response = await fetch(`${API_URL}/api/orders/latest`, {
        headers: {
          Authorization: `Bearer ${token}`
        }
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Could not load latest order')
      }

      if (data.order) {
        setPlacedOrder({
          order_id: data.order.id,
          status: data.order.status,
          total: data.order.total,
          delivery_address: data.order.delivery_address
        })

        setTrackingData(data)
      } else {
        setPlacedOrder(null)
        setTrackingData(null)
      }
    } catch (error) {
      console.error('Latest order error:', error)
    }
  }

  async function updateQuantity(dishId, quantity) {
    if (quantity < 1) {
      await removeCartItem(dishId)
      return
    }

    try {
      const response = await fetch(
        `${API_URL}/api/cart/item/${dishId}`,
        {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`
          },
          body: JSON.stringify({ quantity })
        }
      )

      if (!response.ok) {
        const data = await response.json()
        throw new Error(data.detail || 'Quantity update failed')
      }

      setOrderPreview(null)
      await fetchCart()
    } catch (error) {
      alert(error.message)
    }
  }

  async function removeCartItem(dishId) {
    try {
      const response = await fetch(
        `${API_URL}/api/cart/item/${dishId}`,
        {
          method: 'DELETE',
          headers: {
            Authorization: `Bearer ${token}`
          }
        }
      )

      if (!response.ok) {
        const data = await response.json()
        throw new Error(data.detail || 'Remove failed')
      }

      setOrderPreview(null)
      await fetchCart()
    } catch (error) {
      alert(error.message)
    }
  }

  // NEW: Direct backend preview
  async function previewOrder() {
    setOrderPreview(null)
    setApprovalMessage('')

    try {
      const response = await fetch(`${API_URL}/api/orders/preview`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`
        }
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Preview failed')
      }

      setOrderPreview(data)
    } catch (error) {
      setApprovalMessage(error.message)
    }
  }

  // NEW: Explicit user approval button
  async function approveOverLimit() {
    if (!orderPreview?.confirmation_id) return
    if (orderPreview.over_limit_approved) return

    const confirmed = window.confirm(
      `Do you explicitly approve this order amount of ₹${orderPreview.total}?`
    )

    if (!confirmed) return

    setApprovalLoading(true)
    setApprovalMessage('')

    try {
      const response = await fetch(
        `${API_URL}/api/orders/approve-over-limit`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`
          },
          body: JSON.stringify({
            confirmation_id: orderPreview.confirmation_id
          })
        }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Approval failed')
      }

      setOrderPreview(prev => ({
        ...prev,
        over_limit_approved: true
      }))

      setApprovalMessage(
        'Additional approval successful. Order is NOT placed yet.'
      )
    } catch (error) {
      setApprovalMessage(error.message)
    } finally {
      setApprovalLoading(false)
    }
  }
  async function placeOrder() {
    if (!orderPreview?.confirmation_id) return

    const confirmed = window.confirm(
      'Are you sure you want to confirm and place this order?'
    )

    if (!confirmed) return

    setPlacingOrder(true)
    setApprovalMessage('')

    try {
      const response = await fetch(
        `${API_URL}/api/orders/place`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`
          },
          body: JSON.stringify({
            confirmation_id: orderPreview.confirmation_id
          })
        }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Order placement failed')
      }

      setPlacedOrder(data)
      setOrderPreview(null)
      setApprovalMessage('Order placed successfully!')
      await fetchCart()
    } catch (error) {
      setApprovalMessage(error.message)
    } finally {
      setPlacingOrder(false)
    }
  }
  async function trackOrder() {
  if (!placedOrder?.order_id) return

  setTrackingLoading(true)
  setTrackingMessage('')

  try {
    const response = await fetch(
      `${API_URL}/api/orders/${placedOrder.order_id}/track`,
      {
        headers: {
          Authorization: `Bearer ${token}`
        }
      }
    )

    const data = await response.json()

    if (!response.ok) {
      throw new Error(data.detail || 'Tracking failed')
    }

    setTrackingData(data)
  } catch (error) {
    setTrackingMessage(error.message)
  } finally {
    setTrackingLoading(false)
  }
}
async function simulateNextStatus() {
  if (!placedOrder?.order_id) return

  setTrackingLoading(true)
  setTrackingMessage('')

  try {
    const response = await fetch(
      `${API_URL}/api/orders/${placedOrder.order_id}/simulate-next`,
      {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`
        }
      }
    )

    const data = await response.json()

    if (!response.ok) {
      throw new Error(data.detail || 'Status update failed')
    }

    setPlacedOrder(prev => ({
      ...prev,
      status: data.status
    }))

    const trackResponse = await fetch(
      `${API_URL}/api/orders/${placedOrder.order_id}/track`,
      {
        headers: {
          Authorization: `Bearer ${token}`
        }
      }
    )

    const trackData = await trackResponse.json()

    if (!trackResponse.ok) {
      throw new Error(trackData.detail || 'Tracking refresh failed')
    }

    setTrackingData(trackData)

  } catch (error) {
    setTrackingMessage(error.message)
  } finally {
    setTrackingLoading(false)
  }
}
  async function sendMessage(text = message) {
    const cleanText = text.trim()

    if (!cleanText || loadingChat) return

    const previousHistory = messages.map(item => ({
      role: item.role,
      text: item.text
    }))

    setMessages(prev => [
      ...prev,
      {
        role: 'user',
        text: cleanText
      },
      {
        role: 'assistant',
        text: '',
        tool_trace: []
      }
    ])

    setMessage('')
    setLoadingChat(true)

    let assistantText = ''
    let toolTrace = []

    function updateAssistant() {
      setMessages(prev => {
        const updated = [...prev]
        const lastIndex = updated.length - 1

        if (updated[lastIndex]?.role === 'assistant') {
          updated[lastIndex] = {
            ...updated[lastIndex],
            text: assistantText,
            tool_trace: [...toolTrace]
          }
        }

        return updated
      })
    }

    try {
      const response = await fetch(`${API_URL}/api/chat/stream`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          message: cleanText,
          history: previousHistory
        })
      })

      if (!response.ok) {
        let errorMessage = 'Streaming request failed'

        try {
          const data = await response.json()
          errorMessage = data.detail || errorMessage
        } catch {
          // Keep default message
        }

        throw new Error(errorMessage)
      }

      if (!response.body) {
        throw new Error('Streaming response is not available')
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder()

      let buffer = ''

      function processEvent(eventText) {
        const line = eventText
          .split('\n')
          .find(item => item.startsWith('data: '))

        if (!line) return

        const data = JSON.parse(line.slice(6))

        if (data.type === 'text') {
          assistantText += data.text
          updateAssistant()
        }

        if (data.type === 'tool') {
          if (data.status === 'running') {
            toolTrace.push({
              tool: data.tool,
              status: 'running'
            })
          } else {
            const index = toolTrace.findLastIndex(
              item =>
                item.tool === data.tool &&
                item.status === 'running'
            )

            if (index !== -1) {
              toolTrace[index].status = data.status
            } else {
              toolTrace.push({
                tool: data.tool,
                status: data.status
              })
            }
          }

          updateAssistant()
        }

        if (data.type === 'error') {
          assistantText +=
            (assistantText ? '\n' : '') +
            data.message

          updateAssistant()
        }
      }

      while (true) {
        const { value, done } = await reader.read()

        if (done) break

        buffer += decoder.decode(value, {
          stream: true
        })

        const events = buffer.split('\n\n')
        buffer = events.pop() || ''

        for (const eventText of events) {
          if (eventText.trim()) {
            processEvent(eventText)
          }
        }
      }

      buffer += decoder.decode()

      if (buffer.trim()) {
        processEvent(buffer)
      }

      updateAssistant()
      await fetchCart()
      setOrderPreview(null)
      setApprovalMessage('')
    } catch (error) {
      assistantText = `Sorry, error: ${error.message}`
      updateAssistant()
    } finally {
      setLoadingChat(false)
    }
  }

  function handleSubmit(event) {
    event.preventDefault()
    sendMessage()
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      sendMessage()
    }
  }

  function formatPrice(value) {
    return `₹${Number(value || 0).toFixed(2)}`
  }

  if (!token) {
    return (
      <div className="login-page">
        <div className="login-card">
          <div className="brand">
            <span className="brand-icon">🍔</span>
            <h1>Twiggy Genie</h1>
          </div>

          <p className="login-subtitle">
            Your AI-powered food ordering assistant
          </p>

         <form onSubmit={isSignup ? signup : login}>
  {isSignup && (
    <>
      <label>Full Name</label>
      <input
        type="text"
        placeholder="Enter your name"
        value={name}
        onChange={e => setName(e.target.value)}
        required
      />

      <label>City</label>
      <input
        type="text"
        placeholder="Enter your city"
        value={city}
        onChange={e => setCity(e.target.value)}
        required
      />

      <label>Delivery Address</label>
      <input
        type="text"
        placeholder="Enter your address (optional)"
        value={address}
        onChange={e => setAddress(e.target.value)}
      />
    </>
  )}

  <label>Email address</label>
  <input
    type="email"
    placeholder="Enter your email"
    value={email}
    onChange={e => setEmail(e.target.value)}
    required
  />

  <label>Password</label>
  <input
    type="password"
    placeholder="Enter your password"
    value={password}
    onChange={e => setPassword(e.target.value)}
    minLength={6}
    required
  />

  {loginError && (
    <p className="error-message">{loginError}</p>
  )}

  <button
    type="submit"
    className="login-button"
    disabled={loginLoading}
  >
    {loginLoading
      ? 'Please wait...'
      : isSignup ? 'Create Account' : 'Login'}
  </button>

  <p style={{ textAlign: 'center', marginTop: '15px' }}>
    {isSignup ? 'Already have an account?' : "Don't have an account?"}
    <button
      type="button"
      onClick={() => {
        setIsSignup(!isSignup)
        setLoginError('')
      }}
      style={{
        border: 'none',
        background: 'none',
        color: '#ff851b',
        cursor: 'pointer',
        fontWeight: 'bold'
      }}
    >
      {isSignup ? 'Login' : 'Sign Up'}
    </button>
  </p>
</form>
        </div>
      </div>
    )
  }

  return (
    <div className="app-container">

      <aside className="sidebar">
        <div className="brand sidebar-brand">
          <span className="brand-icon">🍔</span>
          <h2>Twiggy Genie</h2>
        </div>

        <button
          className="new-chat-button"
          onClick={() => {
            setMessages([
              {
                role: 'assistant',
                text: 'Hello! What would you like to order today?',
                tool_trace: []
              }
            ])
          }}
        >
          + New Chat
        </button>

        <div className="sidebar-bottom">
          <div className="user-info">
            <div className="user-avatar">U</div>
            <div>
              <strong>User</strong>
              <small>Logged in</small>
            </div>
          </div>

          <button
            className="logout-button"
            onClick={logout}
          >
            Logout
          </button>
        </div>
      </aside>

      <main className="chat-section">
        <header className="chat-header">
          <div>
            <h2>AI Food Assistant</h2>
            <p>
              <span className="online-dot"></span>
              Online · Ready to help
            </p>
          </div>
        </header>

        <div className="messages-container">
          {messages.length === 0 && (
            <div className="welcome-message">
              <div className="welcome-icon">🍽️</div>
              <h2>What are you craving today?</h2>
              <p>
                Search restaurants, explore menus and order food
                using natural language.
              </p>

              <div className="suggestions">
                <button
                  onClick={() =>
                    sendMessage('Find vegetarian restaurants')
                  }
                >
                  Find veg restaurants
                </button>

                <button
                  onClick={() =>
                    sendMessage('Show popular restaurants')
                  }
                >
                  Popular restaurants
                </button>

                <button
                  onClick={() =>
                    sendMessage('Show my cart')
                  }
                >
                  View my cart
                </button>
              </div>
            </div>
          )}

          {messages.map((item, index) => (
            <div
              key={index}
              className={`message-row ${item.role}`}
            >
              <div className="message-avatar">
                {item.role === 'assistant' ? '🍔' : 'U'}
              </div>

              <div className="message-content">
                <div className="message-bubble">
                  {item.text || (
                    item.role === 'assistant' && loadingChat
                      ? 'Thinking...'
                      : ''
                  )}
                </div>

                {item.tool_trace?.length > 0 && (
                  <div className="tool-trace">
                    <strong>Tool activity</strong>

                    {item.tool_trace.map((tool, toolIndex) => (
                      <div
                        className="tool-item"
                        key={`${tool.tool}-${toolIndex}`}
                      >
                        <span>
                          {tool.status === 'running'
                            ? '⏳'
                            : tool.status === 'completed'
                              ? '✓'
                              : '✕'}
                        </span>

                        <span>{tool.tool}</span>
                        <small>{tool.status}</small>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}

          <div ref={messagesEndRef} />
        </div>

        <div className="chat-input-area">
          <form onSubmit={handleSubmit}>
            <textarea
              value={message}
              onChange={event => setMessage(event.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask Twiggy Genie anything..."
              rows={1}
              disabled={loadingChat}
            />

            <button
              type="submit"
              disabled={loadingChat || !message.trim()}
            >
              {loadingChat ? '...' : '➤'}
            </button>
          </form>

          <small>
            Twiggy Genie can make mistakes. Review your order before confirming.
          </small>
        </div>
      </main>

      <aside className="cart-section">
        <div className="cart-header">
          <div>
            <h2>🛒 Your Cart</h2>
            <p>{cart.items.length} item(s)</p>
          </div>

          <button
            className="refresh-button"
            onClick={fetchCart}
            disabled={cartLoading}
          >
            {cartLoading ? '...' : '↻'}
          </button>
        </div>

        <div className="cart-items">
          {cart.items.length === 0 ? (
            <div className="empty-cart">
              <div>🛍️</div>
              <h3>Your cart is empty</h3>
              <p>Ask Genie to add something delicious.</p>
            </div>
          ) : (
            cart.items.map(item => (
              <div
                className="cart-item"
                key={item.dish_id}
              >
                <div className="cart-item-info">
                  <strong>{item.name}</strong>

                  <span>
                    {formatPrice(item.price)} each
                  </span>

                  <strong className="item-subtotal">
                    {formatPrice(item.subtotal)}
                  </strong>
                </div>

                <div className="cart-item-actions">
                  <div className="quantity-control">
                    <button
                      onClick={() =>
                        updateQuantity(
                          item.dish_id,
                          item.quantity - 1
                        )
                      }
                    >
                      −
                    </button>

                    <span>{item.quantity}</span>

                    <button
                      onClick={() =>
                        updateQuantity(
                          item.dish_id,
                          item.quantity + 1
                        )
                      }
                    >
                      +
                    </button>
                  </div>

                  <button
                    className="remove-button"
                    onClick={() =>
                      removeCartItem(item.dish_id)
                    }
                  >
                    Remove
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        <div className="cart-footer">
          <div className="cart-total">
            <span>Subtotal</span>
            <strong>{formatPrice(cart.total)}</strong>
          </div>

          <div className="cart-total">
            <span>Delivery fee</span>
            <strong>₹0.00</strong>
          </div>

          <div className="cart-total grand-total">
            <span>Total</span>
            <strong>{formatPrice(cart.total)}</strong>
          </div>

          <button
            className="checkout-button"
            disabled={cart.items.length === 0 || loadingChat}
            onClick={previewOrder}
          >
            Preview Order
          </button>

          {orderPreview && (
            <div className="approval-panel">
              <h3>Order Preview</h3>

              <p>
                Total: {formatPrice(orderPreview.total)}
              </p>

              {orderPreview.requires_additional_confirmation && (
                <>
                  {!orderPreview.over_limit_approved ? (
                    <button
                      className="approval-button"
                      onClick={approveOverLimit}
                      disabled={approvalLoading}
                    >
                      {approvalLoading
                        ? 'Approving...'
                        : 'Approve Amount Above ₹2,000'}
                    </button>
                  ) : (
                    <p className="approval-success">
                      ✓ Additional approval successful
                    </p>
                  )}
                </>
              )}
              {(!orderPreview.requires_additional_confirmation ||
  orderPreview.over_limit_approved) && (
  <button
    className="approval-button"
    onClick={placeOrder}
    disabled={placingOrder}
  >
    {placingOrder ? 'Placing Order...' : 'Confirm & Place Order'}
  </button>
)}

              {approvalMessage && (
                <p className="approval-message">
                  {approvalMessage}
                </p>
              )}

              <p className="cart-note">
                Approval does not place the order. Final confirmation is separate.
              </p>
            </div>
          )}
           {placedOrder && placedOrder.status?.toUpperCase() !== 'CANCELLED' && (
  <div className="approval-panel">
    <h3>🎉 Order Confirmed!</h3>

    <p>Order ID: #{placedOrder.order_id}</p>

    <p>
      Total: {formatPrice(placedOrder.total)}
    </p>

    <p>
      Status: <strong>{placedOrder.status}</strong>
    </p>

    <p>
      Delivery Address: {placedOrder.delivery_address}
    </p>

    <button
      className="approval-button"
      onClick={trackOrder}
      disabled={trackingLoading}
    >
      {trackingLoading ? 'Tracking...' : 'Track My Order'}
    </button>
    <button
  className="approval-button"
  onClick={simulateNextStatus}
  disabled={trackingLoading}
>
  {trackingLoading ? 'Updating...' : 'Simulate Next Status'}
</button>

    {trackingMessage && (
      <p className="approval-message">
        {trackingMessage}
      </p>
    )}

    {trackingData && (
      <div>
        <h4>Order Tracking Details</h4>

        <p>
          Current Status: <strong>{trackingData.order.status}</strong>
        </p>

        <p>
          Order Total: {formatPrice(trackingData.order.total)}
        </p>
      </div>
    )}
  </div>
)}
          {approvalMessage && !orderPreview && (
            <p className="approval-message">
              {approvalMessage}
            </p>
          )}

          <p className="cart-note">
            You must review and confirm before an order is placed.
          </p>
        </div>
      </aside>

    </div>
  )
}

export default App