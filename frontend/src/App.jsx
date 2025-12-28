import { useEffect, useMemo, useState } from 'react'

const API_BASE = import.meta.env.VITE_API_BASE || '/api'

const menus = [
  { key: 'supplier-check', label: '供应商校验', desc: '缺失映射检查与候选' },
  { key: 'sync-audit', label: '同步审计', desc: '即将上线' },
  { key: 'data-health', label: '数据健康', desc: '即将上线' },
  { key: 'settings', label: '系统设置', desc: '即将上线' }
]

const emptyResult = {
  eorder_id: null,
  customer_code: '',
  customer_name: '',
  match_degree: '',
  result: '',
  action: '',
  sync_grasp_id: '',
  btype: null,
  candidates: []
}

const readJsonSafe = async (res) => {
  const text = await res.text()
  if (!text) return null
  try {
    return JSON.parse(text)
  } catch {
    return null
  }
}

export default function App() {
  const [token, setToken] = useState(localStorage.getItem('auth_token') || '')
  const [user, setUser] = useState(null)
  const [loginError, setLoginError] = useState('')
  const [loginForm, setLoginForm] = useState({ usercode: '', password: '' })
  const [activeMenu, setActiveMenu] = useState('supplier-check')
  const [checkForm, setCheckForm] = useState({ supplier_code: '', eorder_id: '' })
  const [checkResult, setCheckResult] = useState(emptyResult)
  const [checkStatus, setCheckStatus] = useState('idle')
  const [pendingList, setPendingList] = useState([])
  const [pendingStatus, setPendingStatus] = useState('idle')
  const [pendingError, setPendingError] = useState('')
  const [selectedPending, setSelectedPending] = useState(null)
  const [selectedCandidate, setSelectedCandidate] = useState(null)
  const [mapStatus, setMapStatus] = useState('idle')

  useEffect(() => {
    if (!token) {
      setUser(null)
      return
    }
    fetch(`${API_BASE}/auth/me`, {
      headers: { Authorization: `Bearer ${token}` }
    })
      .then(async (res) => {
        if (!res.ok) throw new Error('auth failed')
        const payload = await readJsonSafe(res)
        if (!payload) throw new Error('auth failed')
        return payload
      })
      .then((data) => setUser(data))
      .catch(() => {
        setUser(null)
        setToken('')
        localStorage.removeItem('auth_token')
      })
  }, [token])

  useEffect(() => {
    setSelectedCandidate(null)
    setMapStatus('idle')
  }, [checkResult.eorder_id, checkResult.match_degree])

  const menuMeta = useMemo(() => menus.find((m) => m.key === activeMenu), [activeMenu])

  const handleLogin = async (event) => {
    event.preventDefault()
    setLoginError('')
    try {
      const res = await fetch(`${API_BASE}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(loginForm)
      })
      const payload = await readJsonSafe(res)
      if (!res.ok) {
        throw new Error(payload?.detail || '登录失败')
      }
      if (!payload) {
        throw new Error('服务器返回空响应')
      }
      setToken(payload.token)
      localStorage.setItem('auth_token', payload.token)
      setUser({ usercode: payload.usercode, fullname: payload.fullname })
    } catch (err) {
      setLoginError(err.message || '登录失败')
    }
  }

  const handleLogout = () => {
    setUser(null)
    setToken('')
    localStorage.removeItem('auth_token')
  }

  const runCheck = async (checkOnly, override = {}) => {
    setCheckStatus('loading')
    setCheckResult(emptyResult)
    setSelectedCandidate(null)
    setMapStatus('idle')
    const trimmedSupplier = override.supplier_code ?? checkForm.supplier_code.trim()
    const eorderInput = override.eorder_id ?? checkForm.eorder_id
    const payload = {
      supplier_code: trimmedSupplier || null,
      eorder_id: eorderInput ? Number(eorderInput) : null,
      check_only: checkOnly
    }
    if (!payload.supplier_code && !payload.eorder_id) {
      setCheckStatus('error')
      setCheckResult({ ...emptyResult, result: '请输入 supplier_code 或 eorder_id' })
      return
    }
    if (payload.supplier_code && payload.eorder_id) {
      setCheckStatus('error')
      setCheckResult({ ...emptyResult, result: '请只填写其中一个条件' })
      return
    }

    try {
      const res = await fetch(`${API_BASE}/suppliers/check`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify(payload)
      })
      const data = await readJsonSafe(res)
      if (!res.ok) {
        throw new Error(data?.detail || `检查失败 (${res.status})`)
      }
      if (!data) {
        throw new Error('服务器返回空响应')
      }
      setCheckResult(data)
      setCheckStatus('done')
    } catch (err) {
      setCheckStatus('error')
      setCheckResult({ ...emptyResult, result: err.message || '检查失败' })
    }
  }

  const loadPending = async () => {
    setPendingStatus('loading')
    setPendingError('')
    try {
      const res = await fetch(`${API_BASE}/suppliers/pending`, {
        headers: { Authorization: `Bearer ${token}` }
      })
      const data = await readJsonSafe(res)
      if (!res.ok) {
        throw new Error(data?.detail || `加载未映射列表失败 (${res.status})`)
      }
      if (!data) {
        throw new Error('服务器返回空响应')
      }
      setPendingList(Array.isArray(data.items) ? data.items : [])
      setPendingStatus('done')
    } catch (err) {
      setPendingStatus('error')
      setPendingError(err.message || '加载未映射列表失败')
    }
  }

  const runMap = async () => {
    if (!selectedCandidate || !checkResult.eorder_id) return
    setMapStatus('loading')
    try {
      const res = await fetch(`${API_BASE}/suppliers/map`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          eorder_id: checkResult.eorder_id,
          grasp_id: String(selectedCandidate.typeId)
        })
      })
      const data = await readJsonSafe(res)
      if (!res.ok) {
        throw new Error(data?.detail || `映射失败 (${res.status})`)
      }
      if (!data) {
        throw new Error('服务器返回空响应')
      }
      setCheckResult((prev) => ({ ...prev, ...data }))
      setMapStatus('done')
    } catch (err) {
      setMapStatus('error')
      setCheckResult((prev) => ({ ...prev, result: err.message || '映射失败' }))
    }
  }

  if (!user) {
    return (
      <div className="login-page">
        <div className="login-card">
          <div className="badge">EOrder Sync</div>
          <h1>供应商映射控制台</h1>
          <p className="muted">请使用 MSSQL 登录用户进行认证。</p>
          <form onSubmit={handleLogin} className="login-form">
            <label>
              <span>用户名</span>
              <input
                value={loginForm.usercode}
                onChange={(e) => setLoginForm({ ...loginForm, usercode: e.target.value })}
                placeholder="usercode"
                required
              />
            </label>
            <label>
              <span>密码</span>
              <input
                type="password"
                value={loginForm.password}
                onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })}
                placeholder="password"
                required
              />
            </label>
            {loginError ? <div className="error">{loginError}</div> : null}
            <button type="submit">登录</button>
          </form>
        </div>
      </div>
    )
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">ES</div>
          <div>
            <div className="brand-title">EOrder Sync</div>
            <div className="brand-sub">信息系统</div>
          </div>
        </div>
        <div className="menu">
          {menus.map((item) => (
            <button
              key={item.key}
              type="button"
              className={item.key === activeMenu ? 'active' : ''}
              onClick={() => setActiveMenu(item.key)}
            >
              <span>{item.label}</span>
              <small>{item.desc}</small>
            </button>
          ))}
        </div>
        <div className="user-card">
          <div className="user-name">{user.fullname}</div>
          <div className="user-code">{user.usercode}</div>
          <button type="button" onClick={handleLogout} className="ghost">
            退出登录
          </button>
        </div>
      </aside>
      <main className="main">
        <header className="main-header">
          <div>
            <h2>{menuMeta?.label}</h2>
            <p className="muted">{menuMeta?.desc}</p>
          </div>
          <div className="status-chip">已认证</div>
        </header>

        {activeMenu === 'supplier-check' ? (
          <section className="panel">
            <div className="panel-head">
              <div>
                <h3>缺失映射检查</h3>
                <p className="muted">仅检查 GRASP_ID 为空的记录，返回候选 btype。</p>
              </div>
            </div>
            <div className="panel-body">
              <div className="form-grid">
                <label>
                  <span>supplier_code</span>
                  <input
                    value={checkForm.supplier_code}
                    onChange={(e) => setCheckForm({ ...checkForm, supplier_code: e.target.value })}
                    placeholder="例如: B0831605"
                  />
                </label>
                <label>
                  <span>eorder_id</span>
                  <input
                    value={checkForm.eorder_id}
                    onChange={(e) => setCheckForm({ ...checkForm, eorder_id: e.target.value })}
                    placeholder="例如: 13173"
                  />
                </label>
              </div>
              <div className="actions">
                <button type="button" onClick={() => runCheck(true)} disabled={checkStatus === 'loading'}>
                  {checkStatus === 'loading' ? '检查中...' : '仅检查'}
                </button>
                <button type="button" onClick={() => runCheck(false)} disabled={checkStatus === 'loading'}>
                  {checkStatus === 'loading' ? '检查中...' : '检查并映射'}
                </button>
                <button
                  type="button"
                  className="ghost"
                  onClick={() => {
                    setCheckForm({ supplier_code: '', eorder_id: '' })
                    setCheckResult(emptyResult)
                    setCheckStatus('idle')
                    setSelectedPending(null)
                    setSelectedCandidate(null)
                  }}
                >
                  重置
                </button>
              </div>

              <div className="result-block">
                <div className="result-row">
                  <div>
                    <span className="label">EORDER_ID</span>
                    <strong>{checkResult.eorder_id || '-'}</strong>
                  </div>
                  <div>
                    <span className="label">UserCode</span>
                    <strong>{checkResult.customer_code || '-'}</strong>
                  </div>
                  <div>
                    <span className="label">UserName</span>
                    <strong>{checkResult.customer_name || '-'}</strong>
                  </div>
                  <div>
                    <span className="label">匹配程度</span>
                    <strong>{checkResult.match_degree || '-'}</strong>
                  </div>
                  <div>
                    <span className="label">结果</span>
                    <strong>{checkResult.result || '-'}</strong>
                  </div>
                </div>

                {checkResult.candidates && checkResult.candidates.length > 0 ? (
                  <div className="candidate-list">
                    <div className="section-title">候选 btype</div>
                    <div className="candidate-grid">
                      {checkResult.candidates.map((c) => (
                        <button
                          type="button"
                          className={`candidate-card${selectedCandidate?.typeId === c.typeId ? ' selected' : ''}`}
                          key={`${c.typeId}-${c.userCode}`}
                          onClick={() => setSelectedCandidate(c)}
                        >
                          <div className="candidate-id">{c.typeId}</div>
                          <div className="candidate-name">{c.FullName}</div>
                          <div className="candidate-code">{c.userCode}</div>
                        </button>
                      ))}
                    </div>
                    {checkResult.match_degree === '未匹配' && !checkResult.sync_grasp_id ? (
                      <div className="mapping-actions">
                        <div className="mapping-hint">
                          {selectedCandidate
                            ? `已选择: ${selectedCandidate.FullName} (${selectedCandidate.userCode})`
                            : '请选择一个候选进行映射'}
                        </div>
                        <button
                          type="button"
                          onClick={runMap}
                          disabled={!selectedCandidate || mapStatus === 'loading'}
                        >
                          {mapStatus === 'loading' ? '映射中...' : '写入映射'}
                        </button>
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <div className="candidate-empty">候选 btype: 无</div>
                )}

                <div className="pending-section">
                  <div className="pending-header">
                    <div>
                      <div className="section-title">未映射客户列表</div>
                      <div className="muted small">
                        {pendingStatus === 'done' ? `共 ${pendingList.length} 条` : '从数据库加载待映射客户'}
                      </div>
                    </div>
                    <div className="pending-actions">
                      <button type="button" className="ghost" onClick={loadPending} disabled={pendingStatus === 'loading'}>
                        {pendingStatus === 'loading' ? '加载中...' : '加载列表'}
                      </button>
                      <button
                        type="button"
                        onClick={() => selectedPending && runCheck(true, { eorder_id: selectedPending.eorder_id })}
                        disabled={!selectedPending || checkStatus === 'loading'}
                      >
                        检查选中
                      </button>
                      <button
                        type="button"
                        onClick={() => selectedPending && runCheck(false, { eorder_id: selectedPending.eorder_id })}
                        disabled={!selectedPending || checkStatus === 'loading'}
                      >
                        映射选中
                      </button>
                    </div>
                  </div>
                  {pendingStatus === 'error' ? (
                    <div className="candidate-empty">{pendingError}</div>
                  ) : null}
                  {pendingList.length > 0 ? (
                    <div className="pending-table">
                      <div className="pending-row pending-head">
                        <span>EORDER_ID</span>
                        <span>supplier_code</span>
                        <span>customer_name</span>
                      </div>
                      {pendingList.map((row) => (
                        <button
                          type="button"
                          key={`${row.eorder_id}-${row.customer_code}`}
                          className={`pending-row${selectedPending?.eorder_id === row.eorder_id ? ' selected' : ''}`}
                          onClick={() => {
                            setSelectedPending(row)
                            setCheckForm({ supplier_code: '', eorder_id: row.eorder_id ? String(row.eorder_id) : '' })
                          }}
                        >
                          <span>{row.eorder_id ?? '-'}</span>
                          <span>{row.customer_code || '-'}</span>
                          <span>{row.customer_name || '-'}</span>
                        </button>
                      ))}
                    </div>
                  ) : pendingStatus === 'done' ? (
                    <div className="candidate-empty">暂无未映射客户</div>
                  ) : null}
                </div>
              </div>
            </div>
          </section>
        ) : (
          <section className="panel placeholder">
            <h3>功能准备中</h3>
            <p className="muted">该模块将用于后续扩展和菜单管理。</p>
          </section>
        )}
      </main>
    </div>
  )
}
