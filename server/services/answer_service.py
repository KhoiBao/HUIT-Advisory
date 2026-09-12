"""Public answer boundary shared by JSON and streaming chat."""
import re


class AnswerGuard:
    # Provider chunks are arbitrary: inspect complete lines/sentences.
    internal = re.compile(
        r"\b(?:Action(?: Input)?\s*:|Thought\s*:|SECTION [A-F]\b|"
        r"previous turn|from the .*history|can I use|but wait|"
        r"the user asked|the history shows|I (?:should|need to|must)\b|"
        r"dense\s*=|lexical\s*=)", re.I)
    filename = re.compile(r"[^\s|<>]*\.(?:docx?|pdf|xlsx?|txt)\b", re.I)

    def __init__(self, source_ids=(), *, show_citations=True):
        self.pending = ""
        self.source_ids = set(source_ids)
        self.filtered = False
        self.show_citations = show_citations

    def _clean(self, text):
        if self.internal.search(text):
            self.filtered = True
            return ""
        text = re.sub(r"^\s*(?:Final Answer:\s*|```(?:markdown)?\s*$)", "", text, flags=re.I)
        text = self.filename.sub("tài liệu tham khảo", text)
        text = re.sub(r'\b\w+(?:_\w+){2,}\b', 'tài liệu tham khảo', text)
        return re.sub(r"\[(S\d+)\]", lambda m: m[0] if self.show_citations and m[1] in self.source_ids else "", text)

    def feed(self, text, final=False):
        self.pending += text or ""
        output = []
        while True:
            boundary = re.search(r"\n|(?<=[.!?])\s+(?=[A-ZÀ-Ỹ])", self.pending)
            if not boundary:
                break
            end = boundary.end()
            output.append(self._clean(self.pending[:end]))
            self.pending = self.pending[end:]
        if len(self.pending) > 16000:
            raise ValueError("Answer contains an oversized unfinished block")
        if final:
            output.append(self._clean(self.pending))
            self.pending = ""
        return "".join(output)
