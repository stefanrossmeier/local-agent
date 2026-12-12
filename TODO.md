# Next changes

The initial private repository preserves the current app before the next design/model pass.

1. **Clarify the New chat controls.** There is one New chat action plus a button for every saved conversation. Empty conversations currently also receive the title New chat, so two empty saved chats can make the sidebar show three identical labels. Distinguish the action from saved drafts and avoid accumulating redundant empty chats, while preserving user conversations.
2. **Give the app a memorable, tasteful design.** Use a dark background, a small coherent color palette and a stronger headline. Keep the native Streamlit interface and the changes small.
3. **Restore the previous Qwen chat model.** Switch the default back to `qwen3.5:4b`, rebuild the index marker through setup, and verify native tools, final answers and saved-session continuation. The embedding model remains `qwen3-embedding:0.6b`. The current initial commit still uses Nanbeige; this change is queued for the next pass.

Keep the GitHub repository private until explicitly approved for public release.
