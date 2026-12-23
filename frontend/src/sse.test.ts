import { expect, test } from 'vitest'
import { readEvents, type ServerEvent } from './sse'

async function read(chunks: Uint8Array[]): Promise<ServerEvent[]> {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(chunk))
      controller.close()
    },
  })
  const events: ServerEvent[] = []
  for await (const event of readEvents(body)) events.push(event)
  return events
}

const TEXT = 'event: step\ndata: {"a": 1}\n\n: ping\n\nevent: answer\r\ndata: {"text": "Avería: sí"}\r\n\r\n'
const EXPECTED = [
  { type: 'step', data: { a: 1 } },
  { type: 'answer', data: { text: 'Avería: sí' } },
]

test('reads events and ignores keep-alive comments', async () => {
  expect(await read([new TextEncoder().encode(TEXT)])).toEqual(EXPECTED)
})

test('reads events split at any byte, even inside an accented letter', async () => {
  const bytes = new TextEncoder().encode(TEXT)
  expect(await read([...bytes].map((byte) => new Uint8Array([byte])))).toEqual(EXPECTED)
})
