export function getChatStorageKey({ organizationId, projectId, principalId }) {
  return "echo-chat:" + JSON.stringify([organizationId, projectId, principalId]);
}

export function readChatPreferences(key) {
  try {
    const value = JSON.parse(localStorage.getItem(key));
    return {
      history: Array.isArray(value?.history) ? value.history : [],
      reactions: value?.reactions || {},
      examplePinned: value?.examplePinned ?? true,
    };
  } catch {
    return { history: [], reactions: {}, examplePinned: true };
  }
}

export function saveChatPreferences(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Conversation and source browsing remain available without local storage.
  }
}
