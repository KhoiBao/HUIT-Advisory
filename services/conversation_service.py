def update_conversation(conversation, role, content, context_str, max_len=10):
    """
    Thêm 1 tin nhắn {role: 'user'/'assistant', content: str} vào danh sách.
    Giới hạn độ dài conversation = max_len.
    """
    conversation.append({'role': role, 'content': content, 'context': context_str})
    if len(conversation) > max_len:
        conversation.pop(0)  # Xoá tin cũ nhất
    return conversation