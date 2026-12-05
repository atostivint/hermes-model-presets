import { host, useValue } from '@hermes/plugin-sdk'
import { useEffect, useState } from 'react'
import { jsx, jsxs } from 'react/jsx-runtime'

function PresetsPane(props) {
  const rest = props.rest
  const sessionId = useValue(host.state.focusedStoredSessionId)
  const cwd = useValue(host.state.cwd)
  const [data, setData] = useState({ names: [], source: 'default', presets: {} })

  const query = () => {
    const params = new URLSearchParams()
    if (sessionId) params.set('session_id', sessionId)
    if (cwd) params.set('directory', cwd)
    const suffix = params.toString()
    return suffix ? '/state?' + suffix : '/state'
  }

  const load = async () => {
    try {
      setData(await rest(query()))
    } catch (error) {
      setData({ names: [], source: 'unavailable', presets: {} })
    }
  }

  useEffect(() => {
    load()
  }, [sessionId, cwd])

  useEffect(() => {
    const timer = setInterval(load, 3000)
    return () => clearInterval(timer)
  }, [sessionId, cwd])

  const act = async (path, body) => {
    await rest(path, {
      method: 'POST',
      body: JSON.stringify(body),
      headers: { 'content-type': 'application/json' },
    })
    await load()
  }

  const reply = (id, decision) => act('/reply', { id, decision })
  const grant = (name) => act('/grant', { scope: 'session', key: sessionId || '', name, minutes: 5 })
  const revoke = (name) => act('/revoke', { scope: 'session', key: sessionId || '', name })

  const pending = (data.requests || []).filter((request) => request.status === 'pending')

  const toggle = (name) => act('/toggle', {
    scope: 'session',
    key: sessionId || '',
    name: name,
  })

  const entries = Object.entries(data.presets || {})
  return jsxs('div', {
    className: 'flex h-full flex-col gap-2 p-3 text-sm',
    children: [
      jsx('div', {
        className: 'font-medium',
        children: 'Model presets',
      }),
      jsx('div', {
        className: 'text-(--ui-text-tertiary)',
        children: 'Scope: ' + data.source + ' | active: ' + ((data.names || []).join(', ') || 'none'),
      }),
      jsx('div', {
        className: 'font-medium',
        children: 'Demandes en attente',
      }),
      ...(pending.length
        ? pending.map((request) => jsxs('div', {
          className: 'flex flex-col gap-1 rounded border border-(--ui-border) p-2',
          children: [
            jsx('div', {
              className: 'font-medium',
              children: 'Approbation temporaire pour le preset ' + request.preset + ' (' + request.minutes + ' min)',
            }),
            jsx('div', {
              className: 'text-(--ui-text-tertiary)',
              children: "L'agent en cours peut terminer ; aucun nouvel agent n'utilisera ce preset après expiration.",
            }),
            jsx('div', {
              className: 'text-(--ui-text-tertiary)',
              children: request.id,
            }),
            jsxs('div', {
              className: 'flex gap-2',
              children: [
                jsx('button', {
                  type: 'button',
                  onClick: () => reply(request.id, 'approve'),
                  children: 'Approuver',
                }),
                jsx('button', {
                  type: 'button',
                  onClick: () => reply(request.id, 'refuse'),
                  children: 'Refuser',
                }),
              ],
            }),
          ],
        }))
        : [jsx('div', {
          className: 'text-(--ui-text-tertiary)',
          children: '(aucune demande)',
        })]),
      ...entries.map(([name, preset]) => jsxs('div', {
        className: 'flex flex-col gap-1 border-b border-(--ui-border) pb-2',
        children: [
          jsx('div', {
            className: 'font-medium',
            children: name + (data.names.includes(name) ? ' *' : '')
              + ((data.temporary && data.temporary[name]) ? ' T' : ''),
          }),
          jsx('div', {
            className: 'text-(--ui-text-tertiary)',
            children: String(preset.description || ''),
          }),
          ...(preset.instructions || []).map((line) => jsx('div', { children: '- ' + line })),
          jsxs('div', {
            className: 'flex gap-2',
            children: [
              jsx('button', {
                type: 'button',
                onClick: () => toggle(name),
                children: data.names.includes(name) ? 'Disable' : 'Enable',
              }),
              jsx('button', {
                type: 'button',
                onClick: () => grant(name),
                children: 'Grant 5m',
              }),
              jsx('button', {
                type: 'button',
                onClick: () => revoke(name),
                children: 'Revoke',
              }),
            ],
          }),
        ],
      })),
      jsx('button', {
        type: 'button',
        onClick: () => act('/off', { scope: 'session', key: sessionId || '' }),
        children: 'Disable all in this conversation',
      }),
      jsx('button', {
        type: 'button',
        onClick: () => act('/inherit', { session_id: sessionId || '' }),
        children: 'Inherit project',
      }),
    ],
  })
}

export default {
  id: 'hermes-model-presets',
  name: 'Model presets',
  register(ctx) {
    ctx.register({
      id: 'presets',
      area: 'panes',
      title: 'Presets',
      data: { placement: 'right', width: '300px' },
      render: () => jsx(PresetsPane, { rest: ctx.rest }),
    })
  },
}