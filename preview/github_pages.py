import time


TRANSIENT_RETRY_DELAYS = (5, 10, 20, 40, 40)
TRANSIENT_GITHUB_MARKERS = (
    "unicorn!",
    "we're having a really bad day",
    "unicorns have taken over",
    "whoa there",
    "rate limit",
    "just a moment",
)


class TransientGitHubError(RuntimeError):
    pass


def github_page_state(chrome):
    return chrome.evaluate(
        "({url:location.href,title:document.title,ready:document.readyState,"
        "text:document.body?document.body.innerText.slice(0,300):''})"
    )


def is_transient_github_page(state):
    haystack = " ".join(
        part
        for part in ((state or {}).get("title"), (state or {}).get("text"))
        if part
    ).lower()
    return any(marker in haystack for marker in TRANSIENT_GITHUB_MARKERS)


def wait_for_github_page(chrome, ready, failure_message, timeout=40):
    deadline = time.monotonic() + timeout
    while not chrome.evaluate(ready):
        state = github_page_state(chrome)
        if is_transient_github_page(state) and state.get("ready") == "complete":
            raise TransientGitHubError(f"{failure_message}: {state}")
        if time.monotonic() > deadline:
            if is_transient_github_page(state):
                raise TransientGitHubError(f"{failure_message}: {state}")
            raise RuntimeError(f"{failure_message}: {state}")
        time.sleep(0.1)


def open_github_page(
    chrome,
    url,
    ready,
    failure_message,
    timeout=40,
    delays=TRANSIENT_RETRY_DELAYS,
):
    attempts = len(delays) + 1
    for attempt in range(attempts):
        chrome.request("Page.navigate", {"url": url})
        try:
            wait_for_github_page(chrome, ready, failure_message, timeout=timeout)
            return
        except TransientGitHubError as error:
            if attempt == attempts - 1:
                raise RuntimeError(str(error)) from error
            delay = delays[attempt]
            print(
                f"GitHub returned a transient error page; retrying in {delay}s "
                f"({attempt + 1}/{attempts}): {error}",
                flush=True,
            )
            time.sleep(delay)
