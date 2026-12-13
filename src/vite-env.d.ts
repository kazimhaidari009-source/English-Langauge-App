/// <reference types="vite/client" />

interface ClearpathSpeechResultItem {
  readonly isFinal: boolean;
  readonly 0: { readonly transcript: string };
}

interface ClearpathSpeechResults {
  readonly length: number;
  readonly [index: number]: ClearpathSpeechResultItem;
}

interface ClearpathSpeechRecognitionEvent extends Event {
  readonly results: ClearpathSpeechResults;
  readonly resultIndex: number;
}

interface ClearpathSpeechRecognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: ClearpathSpeechRecognitionEvent) => void) | null;
  onend: (() => void) | null;
  onerror: ((event: Event) => void) | null;
  start(): void;
  stop(): void;
}

interface Window {
  SpeechRecognition?: new () => ClearpathSpeechRecognition;
  webkitSpeechRecognition?: new () => ClearpathSpeechRecognition;
  clearpath?: {
    desktop: boolean;
    platform: string;
    getApiToken(): Promise<string>;
  };
}
