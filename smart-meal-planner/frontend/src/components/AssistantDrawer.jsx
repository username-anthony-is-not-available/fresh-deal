import React, { useState, useRef } from 'react';
import { Send, Mic, MicOff, Camera, Sparkles, X, Globe } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import toast from 'react-hot-toast';
import shoppingListService from '../services/shoppingListService';
import { useSpeechToText } from '../hooks/useSpeechToText';

const AssistantDrawer = ({
  isOpen,
  onClose,
  activeListId,
  initialLanguage = 'en',
  onListUpdated,
}) => {
  const { t } = useTranslation();
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content:
        initialLanguage === 'fr'
          ? 'Bonjour! Dites-moi quoi ajouter, collez une liste, posez une question ou importez une photo.'
          : 'Hi! Tell me what to add, paste a grocery list, ask "how do I...", or snap a photo of your list.',
    },
  ]);
  const [input, setInput] = useState('');
  const [assistantLang, setAssistantLang] = useState(initialLanguage);
  const [sending, setSending] = useState(false);
  const fileInputRef = useRef(null);

  const { isSupported, isListening, startListening, stopListening } = useSpeechToText({
    language: assistantLang,
    onResult: (text) => {
      setInput((prev) => (prev ? `${prev} ${text}` : text));
    },
  });

  if (!isOpen) return null;

  const sendMessage = async (textToSend) => {
    const msg = (textToSend ?? input).trim();
    if (!msg || sending) return;
    setInput('');
    const nextHistory = [...messages, { role: 'user', content: msg }];
    setMessages(nextHistory);
    setSending(true);
    try {
      const res = await shoppingListService.chatAssistant({
        message: msg,
        list_id: activeListId || undefined,
        language: assistantLang,
        history: nextHistory.slice(-6),
      });
      if (res.language) setAssistantLang(res.language);
      setMessages((prev) => [...prev, { role: 'assistant', content: res.reply }]);
      if (onListUpdated && (res.affected_list_id || (res.parsed_items && res.parsed_items.length > 0))) {
        onListUpdated(res.affected_list_id);
      }
    } catch {
      toast.error('Assistant request failed.');
    } finally {
      setSending(false);
    }
  };

  const handlePhotoSelect = async (e) => {
    const file = e.target.files?.[0];
    if (!file || !activeListId) return;
    setSending(true);
    const toastId = toast.loading('Reading list photo...');
    try {
      const res = await shoppingListService.importPhoto(activeListId, file, assistantLang);
      const count = res.items_added?.length || 0;
      toast.success(`Imported ${count} items from photo!`, { id: toastId });
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `Imported ${count} item(s) from ${file.name} and updated store prices.`,
        },
      ]);
      if (onListUpdated) onListUpdated(activeListId);
    } catch {
      toast.error('Failed to parse photo.', { id: toastId });
    } finally {
      setSending(false);
      e.target.value = '';
    }
  };

  return (
    <div
      className="fixed inset-y-0 right-0 z-50 w-full max-w-md bg-white dark:bg-gray-900 shadow-2xl border-l border-gray-200 dark:border-gray-700 flex flex-col"
      role="complementary"
      aria-label={t('ai_assistant', 'AI List Assistant')}
    >
      <div className="p-4 border-b border-gray-200 dark:border-gray-700 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Sparkles className="w-5 h-5 text-primary-600" />
          <h3 className="font-bold text-gray-900 dark:text-white">
            {t('ai_assistant', 'AI List Assistant')}
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setAssistantLang((l) => (l === 'en' ? 'fr' : 'en'))}
            className="flex items-center gap-1 px-2 py-1 rounded text-xs font-semibold border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200"
            title="Switch Assistant Language"
          >
            <Globe className="w-3.5 h-3.5" />
            {assistantLang.toUpperCase()}
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close assistant"
            className="p-1 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800 text-gray-500"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {messages.map((m, idx) => (
          <div
            key={idx}
            className={`p-3 rounded-xl text-sm whitespace-pre-line ${
              m.role === 'user'
                ? 'bg-primary-600 text-white ml-8'
                : 'bg-gray-100 dark:bg-gray-800 text-gray-800 dark:text-gray-100 mr-8'
            }`}
          >
            {m.content}
          </div>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage();
        }}
        className="p-3 border-t border-gray-200 dark:border-gray-700 flex items-center gap-2"
      >
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*,.pdf"
          className="hidden"
          onChange={handlePhotoSelect}
        />
        {activeListId && (
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            title={t('snap_list_photo', 'Photo-to-List')}
            className="p-2 rounded-lg border border-gray-300 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800"
          >
            <Camera className="w-4 h-4" />
          </button>
        )}
        <button
          type="button"
          onClick={() => (isListening ? stopListening() : startListening())}
          disabled={!isSupported}
          title={t('voice_input', 'Voice Input')}
          className={`p-2 rounded-lg border ${
            isListening
              ? 'border-red-500 bg-red-50 text-red-600'
              : 'border-gray-300 dark:border-gray-600 text-gray-600 dark:text-gray-300'
          } ${!isSupported ? 'opacity-40 cursor-not-allowed' : ''}`}
        >
          {isListening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
        </button>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask or paste items..."
          className="flex-1 px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600 dark:bg-gray-800 dark:text-white"
        />
        <button
          type="submit"
          disabled={sending || !input.trim()}
          className="p-2 rounded-lg bg-primary-600 text-white hover:bg-primary-700 disabled:opacity-50"
        >
          <Send className="w-4 h-4" />
        </button>
      </form>
    </div>
  );
};

export default AssistantDrawer;
