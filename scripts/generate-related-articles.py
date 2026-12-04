import os
import re
import frontmatter
import requests
import argparse

# Blacklist words that should never appear in AI-generated content
# Based on humanization guidelines - these words flag content as AI-generated
BLACKLIST_REPLACEMENTS = {
	'comprehensive': 'complete',
	'delve': 'explore',
	'delving': 'exploring',
	'navigate': 'use',
	'navigating': 'using',
	'landscape': 'field',
	'tapestry': 'mix',
	'multifaceted': 'complex',
	'pivotal': 'key',
	'seamless': 'smooth',
	'seamlessly': 'smoothly',
	'robust': 'strong',
	'leverage': 'use',
	'leveraging': 'using',
	'leverages': 'uses',
	'facilitate': 'help',
	'facilitates': 'helps',
	'facilitating': 'helping',
	'paramount': 'important',
	'meticulous': 'careful',
	'meticulously': 'carefully',
	'unwavering': 'steady',
	'underscore': 'highlight',
	'underscores': 'highlights',
	'underscoring': 'highlighting',
}

# Transition words to remove or replace
TRANSITION_REPLACEMENTS = {
	'Moreover, ': '',
	'Furthermore, ': '',
	'Indeed, ': '',
	'Subsequently, ': 'Then, ',
	'Additionally, ': '',
}

# Patterns that indicate LLM prompt leakage - these should NEVER appear in snippets
PROMPT_LEAKAGE_PATTERNS = [
	r'Human:\s*End File',           # Cohere batch file markers
	r'llm-outputs/',                # Debug/temp file paths
	r'outputs-cohere',              # Cohere batch output markers
	r"Don't provide steps nor points",  # System prompt leakage
	r'summerize',                   # Common misspelling in prompts
	r'[\x00-\x08\x0b\x0c\x0e-\x1f]',  # Control characters (except newline, tab, CR)
	r'Generate a snippet',          # System prompt instructions
	r'You are tasked with',         # System prompt preamble
]

def truncate_description(text: str, max_chars: int = 100, max_sentences: int = 2) -> str:
	"""
	Cap a description to at most max_sentences sentences and max_chars characters.

	1. Split into sentences and keep at most max_sentences.
	2. If the result still exceeds max_chars, truncate at the last word
	   boundary before max_chars and append "...".
	"""
	if not text or len(text) <= max_chars:
		return text

	# Split on sentence-ending punctuation followed by a space or end-of-string
	sentences = re.split(r'(?<=[.!?])\s+', text.strip())
	truncated = ' '.join(sentences[:max_sentences]).strip()

	if len(truncated) <= max_chars:
		return truncated

	# Truncate at the last word boundary before max_chars (reserve 3 chars for "...")
	cut = truncated[:max_chars - 3]
	last_space = cut.rfind(' ')
	if last_space > 0:
		cut = cut[:last_space]
	# Remove trailing punctuation fragments before adding ellipsis
	cut = cut.rstrip('.,;:!?')
	return cut + '...'


def detect_prompt_leakage(text: str) -> bool:
	"""
	Detect if text contains LLM prompt artifacts or system instructions.

	Returns True if leakage patterns are found, False otherwise.
	These patterns indicate corrupted content from batch LLM processing
	that should not be displayed to users.
	"""
	if not text:
		return False

	for pattern in PROMPT_LEAKAGE_PATTERNS:
		if re.search(pattern, text, re.IGNORECASE):
			return True
	return False


def sanitize_ai_content(text: str) -> str:
	"""Remove/replace AI-typical words and phrases from generated content."""
	if not text:
		return text

	result = text

	# Replace blacklist words (case-insensitive)
	for bad_word, replacement in BLACKLIST_REPLACEMENTS.items():
		# Match word boundaries to avoid partial replacements
		pattern = re.compile(r'\b' + re.escape(bad_word) + r'\b', re.IGNORECASE)
		result = pattern.sub(replacement, result)

	# Replace transition phrases (case-sensitive for sentence starts)
	for phrase, replacement in TRANSITION_REPLACEMENTS.items():
		result = result.replace(phrase, replacement)

	return result

# Create an argument parser
parser = argparse.ArgumentParser()

# Add the "--dir" flag/argument
parser.add_argument('--dir', type=str)

parser.add_argument('--answers_api_key', type=str)

# Base URL of the Tallyfy Answers instance to query for recommendations.
# Must match the instance that the documentation-pipeline uploaded to in the same run,
# otherwise the regenerated snippets read from a stale index. Workflow passes
# https://staging.answers.tallyfy.com on staging branch; default targets production for main.
parser.add_argument('--base_url', type=str, default='https://answers.tallyfy.com')

args = parser.parse_args()

dir_path = args.dir

ANSWERS_API_KEY = args.answers_api_key

RECOMMEND_ENDPOINT = args.base_url.rstrip('/') + '/collections/tyfy/recommend/'

ANSWERS_HEADERS = {
	'Authorization': ANSWERS_API_KEY
}


def get_recommendations(article_id):
	response = requests.get(RECOMMEND_ENDPOINT + article_id, headers=ANSWERS_HEADERS)
	if response.status_code == 200:
		data = response.json()['message']
		result = []
		for article in data:
			sorted_dict = {k: article['hierarchy'][k] for k in sorted(article['hierarchy'])}
			hierarchy = list(sorted_dict.values())
			header = ""
			for i in hierarchy[-2:-1]:
				header += i + " > "
			# header = header[:-3].replace('"', '')
			header += article['title'].replace('"', '')
			article_url = ""
			if not article['url'].endswith("/"):
				article_url = article['url'] + "/"
			else:
				article_url = article['url']

			# Get raw snippet and check for prompt leakage
			raw_snippet = str(article['snippet']).replace('\n', '').replace('{', '[').replace('}', ']')

			# Detect and reject corrupted snippets from LLM prompt leakage
			if detect_prompt_leakage(raw_snippet):
				print(f"WARNING: Prompt leakage detected in snippet for '{article['title']}' - using title as fallback")
				# Use title as fallback when snippet is corrupted
				sanitized_description = article['title']
			else:
				# Sanitize the snippet to remove AI-typical blacklist words
				sanitized_description = sanitize_ai_content(raw_snippet)

			# Cap description length: max 2 sentences / 100 characters
			sanitized_description = truncate_description(sanitized_description)

			result.append({"header": header,
						   "description": sanitized_description,
						   "url": article_url})
		return result
	else:
		return None


print("Current dir:", dir_path)

EN_CONTENT_PATH = f"{dir_path}"

en_files_list = []
skip_list = ["404.mdx"]

skip_dirs = ["src/content/docs/pro/changelog", "src/content/docs/changelog"]
for path, subdirs, files in os.walk(EN_CONTENT_PATH):
	# Skip if path contains any directory from skip_dirs
	if not any(skip_dir in path for skip_dir in skip_dirs):
		for file in files:
			if file.endswith('.mdx') and file not in skip_list:
				en_files_list.append(os.path.join(path, file))


def related_link_resolves(products_url, base_dir):
	"""
	True if a "/products/..." related-article URL maps to an existing .mdx file.
	Mirrors scripts/validate-internal-links.py:url_to_file_paths so the generator never
	emits a card the link validator would flag as broken. Guards against stale objects
	lingering in the Answers index (e.g. a deleted test page) whose recommend() results
	would otherwise render as dead /products/... links.
	"""
	if products_url.startswith('/products/'):
		path = products_url[len('/products/'):]
	else:
		path = products_url.lstrip('/')
	path = path.rstrip('/')
	if path == '':
		return True
	candidates = [
		os.path.join(base_dir, path, 'index.mdx'),
		os.path.join(base_dir, f"{path}.mdx"),
	]
	return any(os.path.isfile(x) for x in candidates)

for file in en_files_list:
	if file.endswith('.mdx'):
		print(file)
		data = frontmatter.load(file)
		data.content = data.content.split("## Related articles")[0].rstrip()

		result = get_recommendations(data.metadata['id'])
		if result is not None:
			data.content += """

## Related articles
<CardGrid>
"""
			for article in result:
				if not related_link_resolves('/products' + article["url"], EN_CONTENT_PATH):
					print("SKIP stale/broken related link (no matching .mdx): /products" + article["url"])
					continue
				# Each card line ends in LF, like the rest of the page. Until #215 it ended in CRLF,
				# so every page mixed line endings and any text-mode edit rewrote these lines.
				data.content += '<LinkTitleCard header="<b>' + article["header"] + '</b>" href="/products' + article[
					"url"] + '" > ' + \
								article["description"] + ' </LinkTitleCard>' + "\n"
			data.content += """</CardGrid>"""
			data = frontmatter.dumps(data)
			with open(file, "w") as f:
				f.write(data)
		else:
			print("Error for article:", data.metadata['id'])
