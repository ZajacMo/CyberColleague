import { once } from 'node:events'

import { expect, it, vi } from 'vitest'
import { WebSocketServer } from 'ws'

import { DoubaoVoiceSession } from './DoubaoVoiceSession'

it('streams Seeduplex audio, cancels playback on interruption, and flushes the final transcript before closing', async () => {
  const server = new WebSocketServer({ host: '127.0.0.1', port: 0 })
  await once(server, 'listening')
  const address = server.address()
  if (typeof address === 'string' || !address) throw new Error('Expected a local WebSocket port')
  const received = vi.fn()
  server.on('connection', (socket, request) => {
    socket.on('message', (raw) => {
      const event = JSON.parse(raw.toString())
      received(event, request.headers['x-api-key'])
      if (event.type === 'session.create') socket.send(JSON.stringify({ type: 'session.created' }))
      if (event.type === 'input_audio_buffer.commit') {
        const completed = {
          type: 'conversation.item.input_audio_transcription.completed',
          item_id: 'test-turn',
          transcript: '截止时间是星期五。'
        }
        socket.send(JSON.stringify(completed))
        socket.send(JSON.stringify(completed))
      }
      if (event.type === 'session.close') socket.send(JSON.stringify({ type: 'session.closed' }))
    })
  })
  const emit = vi.fn()
  const session = new DoubaoVoiceSession('mock-key', emit, `ws://127.0.0.1:${address.port}`)
  try {
    await session.start()
    const [socket] = server.clients
    expect(received).toHaveBeenCalledWith(
      expect.objectContaining({
        type: 'session.create',
        session: expect.objectContaining({
          model: '1.2.6.1',
          audio: expect.objectContaining({
            input: { format: { type: 'pcm', rate: 16000 } },
            output: expect.objectContaining({ format: { type: 'pcm_s16le', rate: 24000 } })
          })
        })
      }),
      'mock-key'
    )
    session.append(new Uint8Array(640))
    session.append(new Uint8Array(1))
    session.updateScreen('窗口显示活动初稿')
    session.updateScreen('窗口显示活动初稿')
    socket.send(JSON.stringify({ type: 'response.output_audio.delta', delta: 'AAAA' }))
    socket.send(JSON.stringify({ type: 'conversation.item.input_audio_transcription.started' }))
    socket.send(JSON.stringify({ type: 'response.output_audio.delta', delta: 'BBBB' }))
    await vi.waitFor(() => expect(emit).toHaveBeenCalledWith({ type: 'speech-start' }))
    await session.stop()
    expect(received.mock.calls.map(([event]) => event.type)).toEqual([
      'session.create',
      'input_audio_buffer.append',
      'session.update',
      'response.cancel',
      'input_audio_buffer.commit',
      'session.close'
    ])
    expect(emit.mock.calls.map(([event]) => event)).toEqual([
      { type: 'audio', data: 'AAAA' },
      { type: 'speech-start' },
      { type: 'transcript', text: '截止时间是星期五。' }
    ])
  } finally {
    for (const socket of server.clients) socket.terminate()
    await new Promise<void>((resolve) => server.close(() => resolve()))
  }
})
