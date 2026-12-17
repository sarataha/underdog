from underdog.score import LABELS, PROMPTS, extract_label


def test_labels_are_77_unique_intents():
    assert len(LABELS) == 77
    assert len(set(LABELS)) == 77


def test_exact_label_is_kept():
    assert extract_label("card_arrival") == "card_arrival"


def test_longest_label_in_reply_wins():
    # "card_arrival" is also inside a longer reply; the longest named label is taken.
    assert extract_label("The intent is card_arrival.") == "card_arrival"
    assert extract_label("pending_card_payment") == "pending_card_payment"
    assert extract_label("I think pending_card_payment here") == "pending_card_payment"


def test_unknown_reply_is_returned_unchanged():
    assert extract_label("no idea") == "no idea"


def test_labels_prompt_lists_every_label():
    assert all(label in PROMPTS["labels"] for label in LABELS)
