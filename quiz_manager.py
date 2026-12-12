def start_quiz(questions: list[dict]) -> dict:
    return {
        "questions": questions,
        "index": 0,
        "score": 0,
        "answered": [],
        "finished": False,
    }


def get_question(state: dict):
    if state["index"] >= len(state["questions"]):
        return None
    return state["questions"][state["index"]]


def submit_answer(state: dict, questions: list[dict], letter: str):
    if state.get("finished") or state["index"] >= len(questions):
        return None
    if state["index"] in state["answered"]:
        return None

    question = questions[state["index"]]
    chosen = ord(letter) - ord("A")
    correct = chosen == question["answer"]
    if correct:
        state["score"] += 1
    state["answered"].append(state["index"])
    state["index"] += 1
    if state["index"] >= len(questions):
        state["finished"] = True
    return question, correct


def finish_quiz(state: dict) -> dict:
    total = state["index"]
    score = state["score"]
    return {
        "score": score,
        "total": total,
        "percentage": round((score / total) * 100) if total else 0,
    }
