from .models import Summary


def context(session, profile, request):
    data = {
        "request": request, "summary": session.summary,
        "messages": [m.model_dump() for m in session.messages[session.summarized_through:]],
        "task": session.task.model_dump(), "profile": profile,
    }
    if len(str(data)) > 24000:
        raise ValueError("上下文超過本階段上限，請縮短正文或開啟新 Session；未截斷證據")
    return data


def summarize(session, model):
    # A message is one user or assistant entry; only complete turns are consumed.
    end = len(session.messages)
    if end - session.summarized_through < 10:
        return False
    result = model.generate("summary", Summary, {
        "summary": session.summary,
        "messages": [m.model_dump() for m in session.messages[session.summarized_through:end]],
    })
    if not result.text.strip() or len(result.text) > 4000:
        raise ValueError("摘要內容無效；保留原始訊息及摘要游標")
    session.summary = result.text
    session.summarized_through = end
    return True
