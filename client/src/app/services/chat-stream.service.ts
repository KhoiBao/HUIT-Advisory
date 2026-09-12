import { Injectable, SecurityContext } from '@angular/core';
import { DomSanitizer } from '@angular/platform-browser';
import { marked } from 'marked';
import { environment } from '../../environments/environment';
import { ChatFeedbackStatus } from './chat-feedback.service';

export interface ChatSource { id: string; title: string; document_id: string; }
export interface ChatStreamEvent {
  type: 'status' | 'delta' | 'sources' | 'done' | 'error';
  text?: string;
  message?: string;
  sources?: ChatSource[];
  feedback?: ChatFeedbackStatus;
}

@Injectable({ providedIn: 'root' })
export class ChatStreamService {
  // Shared by the full chat page and widget: 2 / 50 ms ≈ 40 characters/second.
  private static readonly DISPLAY_CHARS_PER_TICK = 2;
  private static readonly DISPLAY_INTERVAL_MS = 25;

  constructor(private sanitizer: DomSanitizer) {}

  render(text: string): string {
    // Never trust provider HTML or cached HTML from localStorage.
    const html = marked.parse(text.replace(/\[S\d+\]/g, ''), { async: false, breaks: true, gfm: true });
    return this.sanitizer.sanitize(SecurityContext.HTML, html) || '';
  }

  async send(message: string, signal: AbortSignal, onEvent: (event: ChatStreamEvent) => void): Promise<void> {
    // Keep reading the network while displaying small pieces at a steady pace.
    // Each request owns its queue, so reset/navigation cannot mix replies.
    let queue = Promise.resolve();
    let displayError: unknown;
    let started = false;
    const pause = () => new Promise<void>(resolve => {
      const finish = () => {
        clearTimeout(timer);
        signal.removeEventListener('abort', finish);
        resolve();
      };
      const timer = setTimeout(finish, ChatStreamService.DISPLAY_INTERVAL_MS);
      signal.addEventListener('abort', finish, { once: true });
      if (signal.aborted) finish();
    });
    try {
      await this.readStream(message, signal, event => {
        if (signal.aborted) return;
        if (event.type === 'sources') {
          onEvent(event);
          return;
        }
        if (event.type === 'status') {
          if (!started) onEvent({ type: 'status', message: 'Đang suy nghĩ…' });
          return;
        }
        queue = queue.then(async () => {
          if (signal.aborted || displayError) return;
          if (event.type !== 'delta') {
            onEvent(event);
            return;
          }
          const characters = Array.from(event.text || '');
          for (let index = 0; index < characters.length; index += ChatStreamService.DISPLAY_CHARS_PER_TICK) {
            if (signal.aborted) return;
            started = true;
            onEvent({ type: 'delta', text: characters.slice(index, index + ChatStreamService.DISPLAY_CHARS_PER_TICK).join('') });
            await pause();
          }
        }).catch(error => { displayError = error; });
      });
    } finally {
      await queue;
    }
    signal.throwIfAborted();
    if (displayError) throw displayError;
  }

  private async readStream(message: string, signal: AbortSignal, onEvent: (event: ChatStreamEvent) => void): Promise<void> {
    const response = await fetch(`${environment.apiUrl}/chat/stream`, {
      method: 'POST', credentials: 'include', signal,
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify({ message })
    });
    if (!response.ok || !response.body) {
      throw new Error('Không thể bắt đầu câu trả lời. Vui lòng thử lại.');
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let pending = '';
    let completed = false;
    const frame = (raw: string) => {
      const data = raw.split('\n').filter(line => line.startsWith('data:'))
        .map(line => line.slice(5).trimStart()).join('\n');
      if (!data) return;
      const event = JSON.parse(data) as ChatStreamEvent;
      if (event.type === 'error') throw new Error(event.message || 'Câu trả lời bị gián đoạn.');
      if (event.type === 'done') completed = true;
      onEvent(event);
    };
    try {
      while (!completed) {
        const { value, done } = await reader.read();
        pending += decoder.decode(value, { stream: !done });
        // Backend uses LF; also tolerate CRLF split across network reads.
        pending = pending.replace(/\r\n/g, '\n');
        let boundary: number;
        while ((boundary = pending.indexOf('\n\n')) !== -1) {
          frame(pending.slice(0, boundary));
          pending = pending.slice(boundary + 2);
          if (completed) break;
        }
        if (done) break;
      }
      if (!completed) throw new Error('Kết nối bị ngắt trước khi hoàn tất câu trả lời.');
    } finally {
      await reader.cancel().catch(() => undefined);
      reader.releaseLock();
    }
  }
}
