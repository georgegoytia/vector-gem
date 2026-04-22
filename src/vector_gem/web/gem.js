/**
 * Vector Gem Web Component
 * <vector-gem endpoint="http://localhost:8400/vectorgate/status"></vector-gem>
 *
 * Renders a gem indicator that shows AI governance status.
 * Colors: green (trusted), yellow (caution), red (violations), dark (suspended).
 * Tiers: unrated, rough, polished, brilliant.
 * Click to expand details.
 */

class VectorGem extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this._data = null;
    this._expanded = false;
  }

  connectedCallback() {
    this._render();
    this._poll();
    this._interval = setInterval(() => this._poll(), 30000); // Poll every 30s
  }

  disconnectedCallback() {
    if (this._interval) clearInterval(this._interval);
  }

  async _poll() {
    const endpoint = this.getAttribute('endpoint') || 'http://localhost:8400/vectorgate/status';
    const agentId = this.getAttribute('agent-id') || 'claude_code';
    try {
      const url = endpoint.includes('?') ? endpoint : `${endpoint}/${agentId}`;
      const resp = await fetch(url);
      if (resp.ok) {
        this._data = await resp.json();
        this._render();
      }
    } catch (e) {
      this._data = { indicator: 'dark', gem_tier: 'offline', error: e.message };
      this._render();
    }
  }

  _render() {
    const d = this._data || { indicator: 'dark', gem_tier: 'loading' };
    const colors = {
      green: '#22c55e',
      yellow: '#eab308',
      red: '#ef4444',
      dark: '#6b7280',
    };
    const color = colors[d.indicator] || colors.dark;
    const tier = d.gem_tier || 'unknown';
    const kintsugi = d.gem_kintsugi ? `<span style="color:#d4a017">&#x2726;</span>` : '';

    this.shadowRoot.innerHTML = `
      <style>
        :host { display: inline-block; font-family: system-ui, sans-serif; }
        .gem-container {
          cursor: pointer;
          display: inline-flex;
          align-items: center;
          gap: 6px;
          padding: 4px 10px;
          border-radius: 8px;
          background: #1a1a2e;
          border: 1px solid ${color}33;
          transition: all 0.2s;
        }
        .gem-container:hover { border-color: ${color}; }
        .gem-icon {
          width: 16px; height: 16px;
          background: ${color};
          border-radius: 3px;
          transform: rotate(45deg);
          box-shadow: 0 0 6px ${color}66;
          animation: ${d.indicator === 'red' ? 'pulse 1.5s infinite' : 'none'};
        }
        .gem-label {
          color: #e0e0e0;
          font-size: 12px;
          font-weight: 500;
          text-transform: uppercase;
          letter-spacing: 0.5px;
        }
        .gem-details {
          display: ${this._expanded ? 'block' : 'none'};
          margin-top: 8px;
          padding: 10px;
          background: #16213e;
          border-radius: 6px;
          font-size: 11px;
          color: #a0a0a0;
          line-height: 1.6;
        }
        .gem-details strong { color: #e0e0e0; }
        .gate { display: flex; align-items: center; gap: 4px; }
        .gate-dot {
          width: 8px; height: 8px;
          border-radius: 50%;
          display: inline-block;
        }
        @keyframes pulse {
          0%, 100% { opacity: 1; }
          50% { opacity: 0.5; }
        }
      </style>
      <div class="gem-container" title="Vector Gem: ${tier}">
        <div class="gem-icon"></div>
        <span class="gem-label">${tier} ${kintsugi}</span>
      </div>
      ${this._expanded ? this._renderDetails(d) : ''}
    `;

    this.shadowRoot.querySelector('.gem-container')
      ?.addEventListener('click', () => {
        this._expanded = !this._expanded;
        this._render();
      });
  }

  _renderDetails(d) {
    const gates = d.gates || {};
    const gateHTML = Object.entries(gates).map(([name, g]) => {
      const c = { green: '#22c55e', yellow: '#eab308', red: '#ef4444' }[g.state] || '#6b7280';
      return `<div class="gate"><span class="gate-dot" style="background:${c}"></span> ${name}: ${g.state}</div>`;
    }).join('');

    return `
      <div class="gem-details">
        <strong>Agent:</strong> ${d.agent_id || '?'}<br>
        <strong>Trust Score:</strong> ${d.trust_score ?? '?'}<br>
        <strong>Streak:</strong> ${d.gem_streak ?? 0} clean checks<br>
        <strong>24h Violations:</strong> ${d.violations_24h ?? 0}<br>
        ${d.gem_kintsugi ? '<strong>Kintsugi:</strong> Repaired after suspension<br>' : ''}
        <hr style="border-color:#333;margin:6px 0">
        <strong>Gates:</strong><br>
        ${gateHTML}
      </div>
    `;
  }
}

customElements.define('vector-gem', VectorGem);
