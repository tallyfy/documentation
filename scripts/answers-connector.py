#!/usr/bin/env python3
"""
Tallyfy Answers Connector

Converts MDX files to JSON objects and sends them to the Answers API.
Enhanced with proper validation, error handling, and malformed data prevention.
"""

import json
import os
import frontmatter
import argparse
import requests
import re
import uuid
import logging
from typing import Dict, List, Optional, Any
import sys

# Configure logging
logging.basicConfig(
	level=logging.INFO,
	format='%(asctime)s - %(levelname)s - %(message)s',
	handlers=[
		logging.FileHandler('answers-connector.log'),
		logging.StreamHandler(sys.stdout)
	]
)
logger = logging.getLogger(__name__)


# An MDX comment: `{/*` up to the first `*/}`, across lines. It never matches a plain
# `{org_id}` path placeholder, which the API pages are full of.
MDX_COMMENT_RE = re.compile(r'\{/\*.*?\*/\}', re.DOTALL)


def clean_markdown(markdown_content: str) -> str:
	"""
    Clean markdown content by removing Mermaid diagrams, code blocks, components, and formatting.

    Args:
        markdown_content: Raw markdown content to clean

    Returns:
        Cleaned markdown content as string with Mermaid diagram syntax removed
    """
	if not isinstance(markdown_content, str):
		logger.warning(f"Expected string for markdown content, got {type(markdown_content)}")
		return str(markdown_content) if markdown_content else ""

	content = markdown_content

	try:
		# Step 1: Remove Mermaid diagram blocks specifically (before general code block removal)
		mermaid_pattern = r'```mermaid[\s\S]*?```'
		content = re.sub(mermaid_pattern, '', content, flags=re.MULTILINE)

		# Step 2: Remove other code blocks (content within triple backticks)
		content = re.sub(r'```[^`]*```', '', content, flags=re.DOTALL)

		# Step 3: Remove TabItem blocks and their content
		tab_item_pattern = re.compile(r'<TabItem\s+label=[^>]*>(.*?)</TabItem>', re.DOTALL)
		content = re.sub(tab_item_pattern, '', content)

		# Step 4: Remove Tabs component if it exists
		tabs_pattern = re.compile(r'<Tabs>(.*?)</Tabs>', re.DOTALL)
		content = re.sub(tabs_pattern, '', content)

		# Step 5: Clean up import statements (including Astro imports)
		# Pattern 1: import { ... } from "...";
		import_pattern1 = re.compile(r'import\s+{[^}]*}\s+from\s+[\'"][^\'"]*[\'"];?', re.DOTALL)
		content = re.sub(import_pattern1, '', content)

		# Pattern 2: import ComponentName from "...";
		import_pattern2 = re.compile(r'import\s+\w+\s+from\s+[\'"][^\'"]*[\'"];?', re.DOTALL)
		content = re.sub(import_pattern2, '', content)

		# Pattern 3: import { ... } from '@astrojs/...';
		import_pattern3 = re.compile(r'import\s+{[^}]*}\s+from\s+[\'"]@[^\'"]*[\'"];?', re.DOTALL)
		content = re.sub(import_pattern3, '', content)

		# Pattern 4: import from relative paths like ~/components or @/components
		import_pattern4 = re.compile(r'import\s+.*\s+from\s+[\'"][~@/][^\'"]*[\'"];?', re.DOTALL)
		content = re.sub(import_pattern4, '', content)

		# Step 6: Clean up any leftover triple backticks
		content = re.sub(r'```.*', '', content)

		# Step 7: Remove HTML-style comments, and MDX comments ({/* ... */}), which are
		# authoring notes a reader never sees. Without this they were indexed and could come
		# back as a search snippet (tallyfy/documentation#415).
		content = re.sub(r'<!--.*?-->', '', content, flags=re.DOTALL)
		content = re.sub(MDX_COMMENT_RE, ' ', content)

		# Step 8: Clean up consecutive empty lines (including extra newlines from Mermaid removal)
		content = re.sub(r'\n{3,}', '\n\n', content)

		# Step 9: Remove "Related articles" section
		content = content.split("## Related articles")[0].rstrip()

		# Step 10: Additional cleanup
		content = content.replace("\n", " ").replace("#", "")
		content = ' '.join(content.split())  # Normalize whitespace

	except Exception as e:
		logger.error(f"Error cleaning markdown content: {e}")
		return markdown_content  # Return original if cleaning fails

	return content


def generate_file_hierarchy(file_path: str, root_directory: str) -> Dict[str, str]:
	"""
    Generate hierarchy information from file path.

    Args:
        file_path: Full path to the file
        root_directory: Root directory path

    Returns:
        Dictionary with hierarchy levels (lvl0, lvl1, etc.)
    """
	try:
		current_directory = os.path.dirname(file_path)
		current_directory = current_directory.replace(root_directory, "")
		file_name = os.path.basename(file_path)

		# Build hierarchy from directory structure
		hierarchy_list = current_directory.split('/')
		hierarchy_list = [
			x.replace('-', ' ').replace('_', ' ').title()
			for x in hierarchy_list if x
		]

		# Add title from frontmatter if not an index file
		if file_name != "index.mdx":
			try:
				file_data = frontmatter.load(file_path)
				if 'title' in file_data.metadata:
					hierarchy_list.append(file_data.metadata['title'])
				else:
					logger.warning(f"No title found in frontmatter for {file_path}")
			except Exception as e:
				logger.error(f"Error reading frontmatter for hierarchy in {file_path}: {e}")

		# Convert to hierarchy dictionary
		hierarchy_dict = {}
		for i, value in enumerate(hierarchy_list):
			if value and isinstance(value, str):  # Validate value
				hierarchy_dict[f"lvl{i}"] = value.strip()

		return hierarchy_dict

	except Exception as e:
		logger.error(f"Error generating hierarchy for {file_path}: {e}")
		return {"lvl0": "Unknown"}


def validate_article_data(article_data: Dict[str, Any], file_path: str) -> bool:
	"""
    Validate article data to prevent malformed JSON objects.

    Args:
        article_data: Dictionary containing article data
        file_path: Path to the source file for logging

    Returns:
        True if data is valid, False otherwise
    """
	required_fields = ['title', 'url', 'content', 'hierarchy', 'uid', 'source', 'snippet']

	for field in required_fields:
		if field not in article_data:
			logger.error(f"Missing required field '{field}' in {file_path}")
			return False

		if article_data[field] is None:
			logger.error(f"Field '{field}' is None in {file_path}")
			return False

	# Validate specific field types and constraints
	if not isinstance(article_data['title'], str) or not article_data['title'].strip():
		logger.error(f"Invalid title in {file_path}")
		return False

	if not isinstance(article_data['url'], str) or not article_data['url'].strip():
		logger.error(f"Invalid URL in {file_path}")
		return False

	if not isinstance(article_data['content'], str):
		logger.error(f"Invalid content type in {file_path}")
		return False

	if not isinstance(article_data['hierarchy'], dict):
		logger.error(f"Invalid hierarchy type in {file_path}")
		return False

	if not isinstance(article_data['uid'], str) or not article_data['uid'].strip():
		logger.error(f"Invalid UID in {file_path}")
		return False

	# Validate UID format (should be UUID-like)
	try:
		uuid.UUID(article_data['uid'])
	except ValueError:
		logger.error(f"Invalid UID format in {file_path}: {article_data['uid']}")
		return False

	if not isinstance(article_data['source'], str) or not article_data['source'].strip():
		logger.error(f"Invalid source in {file_path}")
		return False

	if not isinstance(article_data['snippet'], str):
		logger.error(f"Invalid snippet type in {file_path}")
		return False

	# Log content length for monitoring (but don't restrict)
	if len(article_data['content']) > 50000:  # Log if very long content
		logger.info(f"Long content ({len(article_data['content'])} chars) in {file_path}")

	if len(article_data['title']) > 200:
		logger.warning(f"Very long title ({len(article_data['title'])} chars) in {file_path}")

	return True


def process_mdx_file(file_path: str, root_directory: str) -> Optional[Dict[str, Any]]:
	"""
    Process a single MDX file and return article data.

    Args:
        file_path: Path to the MDX file
        root_directory: Root directory path

    Returns:
        Dictionary with article data or None if processing fails
    """
	try:
		# Load frontmatter
		try:
			data = frontmatter.load(file_path)
		except Exception as e:
			logger.error(f"Failed to load frontmatter from {file_path}: {e}")
			return None

		# Generate URL from file path
		url = file_path.split(root_directory)[1].split('.mdx')[0]
		if url.endswith("index"):
			url = url.replace("index", '')
		if not url.startswith('/'):
			url = '/' + url

		# Generate hierarchy
		hierarchy = generate_file_hierarchy(file_path, root_directory)

		# Clean content
		clean_content = clean_markdown(str(data.content))

		# Extract metadata with validation
		metadata = data.metadata

		# Required metadata fields
		if 'title' not in metadata or not metadata['title']:
			logger.error(f"Missing or empty title in {file_path}")
			return None

		if 'id' not in metadata or not metadata['id']:
			logger.error(f"Missing or empty ID in {file_path}")
			return None

		# Get source from hierarchy or default
		source = hierarchy.get('lvl0', 'Unknown')
		if source == 'Unknown':
			logger.warning(f"No source (lvl0) found for {file_path}, using 'Unknown'")

		# Get description/snippet
		snippet = metadata.get('description', '')
		if not snippet:
			# Generate snippet from content if not available
			words = clean_content.split()[:30]  # First 30 words
			snippet = ' '.join(words) + ('...' if len(words) == 30 else '')

		# Build article data
		article_data = {
			"title": str(metadata['title']).strip(),
			"url": str(url).strip(),
			"content": str(clean_content).strip(),
			"hierarchy": hierarchy,
			"uid": str(metadata['id']).strip(),
			"source": str(source).strip(),
			"snippet": str(snippet).strip()
		}

		# Validate the article data
		if not validate_article_data(article_data, file_path):
			return None

		logger.debug(f"Successfully processed {file_path}")
		return article_data

	except Exception as e:
		logger.error(f"Unexpected error processing {file_path}: {e}")
		return None


def invalidate_collection_cache(base_url: str, collection_name: str, api_key: str) -> None:
	"""
    Best-effort invalidation of cached AI overviews for a collection after a re-index.

    The Answers service caches AI overviews per query for up to a day. After we push
    fresh content, those cached overviews can be stale, so we clear them. This is
    DELETE /cache/collections/{collection_name} (see the Answers repo
    app/routers/cache.py). It needs the API key, sent as the same Authorization header
    the batch upload sends (tallyfy/documentation#644). It is intentionally best-effort:
    a failure here is logged but NEVER fails the run, because the index itself uploaded
    fine and the cache will expire on its own within a day even if this call doesn't land.

    Args:
        base_url: Base URL of the Answers API (staging vs prod, same one used for upload)
        collection_name: Name of the collection whose cache to invalidate
        api_key: The Answers API key, as passed to the upload
    """
	cache_url = f"{base_url}/cache/collections/{collection_name}"
	try:
		response = requests.delete(cache_url, headers={"Authorization": api_key}, timeout=60)
		if response.status_code == 200:
			try:
				detail = response.json()
				logger.info(f"Cache invalidated at {base_url}: {detail.get('message', detail)}")
			except Exception:
				logger.info(f"Cache invalidated at {base_url} (status 200)")
		else:
			logger.warning(
				f"Cache invalidation at {base_url} returned status {response.status_code}: {response.text[:200]} "
				f"(continuing - cache will expire on its own within a day)"
			)
	except Exception as e:
		logger.warning(
			f"Cache invalidation at {base_url} failed: {e} "
			f"(continuing - cache will expire on its own within a day)"
		)


def upload_to_answers_api(content_list: List[Dict[str, Any]], collection_name: str, api_key: str, base_urls: List[str]) -> bool:
	"""
    Upload content to Answers API(s).

    Note: the /batch endpoint queues an ASYNC background task. A 200 here means the batch
    was ACCEPTED, not that every object is already searchable - objects finish indexing in
    the background shortly after. So a green upload step does not by itself prove the docs
    are immediately searchable.

    Args:
        content_list: List of article data dictionaries
        collection_name: Name of the collection
        api_key: API key for authentication
        base_urls: List of base URLs of the Answers APIs

    Returns:
        True if all uploads successful, False otherwise
    """
	try:
		# Validate inputs
		if not content_list:
			logger.error("No content to upload")
			return False

		if not collection_name or not api_key or not base_urls:
			logger.error("Missing collection name, API key, or base URLs")
			return False

		# Save to JSON file first
		json_filename = f'data_{collection_name}.json'
		try:
			with open(json_filename, 'w', encoding='utf-8') as f:
				json.dump(content_list, f, ensure_ascii=False, indent=2)
			logger.info(f"Saved {len(content_list)} articles to {json_filename}")
		except Exception as e:
			logger.error(f"Failed to save JSON file: {e}")
			return False

		headers = {
			"Authorization": api_key
		}

		all_successful = True
		
		# Upload to each API endpoint
		for base_url in base_urls:
			logger.info(f"Uploading to {base_url}...")
			
			# Create fresh file handle for each upload
			files = [
				('data', (json_filename, open(json_filename, 'rb'), 'application/json'))
			]

			url = f"{base_url}/collections/{collection_name}/batch"
			logger.info(f"Uploading to {url}")

			try:
				response = requests.post(url, files=files, headers=headers, timeout=300)

				# Close file handle
				files[0][1][1].close()

				if response.status_code == 200:
					logger.info(f"Upload to {base_url} successful!")
					# Re-index succeeded for this endpoint: clear its stale AI-overview cache.
					# Best-effort - never flips all_successful, never raises.
					invalidate_collection_cache(base_url, collection_name, api_key)
				else:
					logger.error(f"Upload to {base_url} failed with status {response.status_code}")
					try:
						error_details = response.json()
						logger.error(f"Error details: {error_details}")
					except:
						logger.error(f"Response text: {response.text}")
					all_successful = False
					
			except Exception as upload_error:
				logger.error(f"Error uploading to {base_url}: {upload_error}")
				files[0][1][1].close()  # Ensure file handle is closed
				all_successful = False

		return all_successful

	except Exception as e:
		logger.error(f"Error uploading to APIs: {e}")
		return False


def main():
	"""Main function to process MDX files and upload to Answers API."""

	# Parse command line arguments
	parser = argparse.ArgumentParser(
		description="Convert MDX files to JSON and upload to Tallyfy Answers API"
	)
	parser.add_argument('--dir', type=str, required=True, help='Directory containing MDX files')
	parser.add_argument('--collection_name', type=str, required=True, help='Collection name in Answers')
	parser.add_argument('--answers_api_key', type=str, required=True, help='Answers API key')
	parser.add_argument('--base_urls', type=str, nargs='+', default=['https://staging.answers.tallyfy.com', 'https://answers.tallyfy.com'], help='Answers API base URLs (space-separated)')
	parser.add_argument('--verbose', '-v', action='store_true', help='Enable verbose logging')

	args = parser.parse_args()

	if args.verbose:
		logging.getLogger().setLevel(logging.DEBUG)

	# Validate directory
	if not os.path.isdir(args.dir):
		logger.error(f"Directory does not exist: {args.dir}")
		sys.exit(1)

	logger.info(f"Processing directory: {args.dir}")
	logger.info(f"Collection: {args.collection_name}")
	logger.info(f"Target APIs: {', '.join(args.base_urls)}")

	# Find MDX files. These two lists are DELIBERATE exclusions, not bugs:
	#   - 404.mdx: the not-found page, never a real doc.
	#   - pro/changelog/**: release notes are intentionally excluded from search. They are
	#     also excluded upstream by generate-ids.py (SKIP_PREFIX), so those files never get
	#     an `id` and would be skipped here anyway as "missing id". Until #475 (2026-11-06)
	#     generate-ids.yml's path filter excluded them too; it no longer does, so a
	#     changelog-only push now starts a run and publishes.
	skip_list = ["404.mdx"]
	skip_dirs = ["src/content/docs/pro/changelog"]

	mdx_files = []
	excluded_files = []  # (path, reason) - matched skip_list / skip_dirs
	for path, subdirs, files in os.walk(args.dir):
		# Skip if path contains any directory from skip_dirs
		in_skip_dir = any(skip_dir in path for skip_dir in skip_dirs)
		for file in files:
			if not file.endswith('.mdx'):
				continue
			full_path = os.path.join(path, file)
			if in_skip_dir:
				excluded_files.append((full_path, "in skip_dirs (excluded source)"))
			elif file in skip_list:
				excluded_files.append((full_path, "in skip_list"))
			else:
				mdx_files.append(full_path)

	logger.info(f"Found {len(mdx_files)} MDX files to process ({len(excluded_files)} excluded by skip rules)")
	if excluded_files:
		logger.info("Excluded by skip rules (deliberate, not indexed):")
		for excluded_file, reason in excluded_files:
			logger.info(f"  - SKIPPED [{reason}]: {excluded_file}")

	# Process files. process_mdx_file() returns None when a file can't be turned into a
	# valid index object - it already logs the specific reason (missing title, missing id,
	# bad frontmatter, failed validation). We collect those here so the end-of-run summary
	# surfaces exactly which files did NOT get indexed and why, instead of failing silently.
	processed_content = []
	failed_files = []

	for file_path in mdx_files:
		article_data = process_mdx_file(file_path, args.dir)
		if article_data:
			processed_content.append(article_data)
		else:
			failed_files.append(file_path)

	# End-of-run indexing summary - prints to stdout so the GitHub Actions log makes it
	# obvious what was indexed, what was skipped, and what failed (and why - see lines above).
	logger.info("=" * 60)
	logger.info("INDEXING SUMMARY")
	logger.info(f"  Processed (will be uploaded): {len(processed_content)}")
	logger.info(f"  Skipped by rules (404 / changelog): {len(excluded_files)}")
	logger.info(f"  Failed validation (NOT indexed, see reasons above): {len(failed_files)}")
	logger.info(f"  Total .mdx discovered: {len(mdx_files) + len(excluded_files)}")
	logger.info("=" * 60)
	if failed_files:
		logger.warning(f"{len(failed_files)} file(s) failed processing and will NOT be indexed:")
		for failed_file in failed_files:
			logger.warning(f"  - FAILED: {failed_file}")

	if not processed_content:
		logger.error("No content was successfully processed")
		sys.exit(1)

	# Upload to API
	success = upload_to_answers_api(
		processed_content,
		args.collection_name,
		args.answers_api_key,
		args.base_urls
	)

	if success:
		logger.info("Process completed successfully!")
		sys.exit(0)
	else:
		logger.error("Upload failed")
		sys.exit(1)


def _purge_sends_the_key() -> bool:
	"""True when the cache purge that follows an upload carries the upload's API key.
	`requests.post` and `requests.delete` are replaced for the call, so nothing reaches
	the network, and the upload's JSON file goes to a temporary folder
	(tallyfy/documentation#644)."""
	import tempfile
	key = "self-test-key"
	purges = []

	class _Reply:
		status_code = 200
		text = ""

		def json(self):
			return {"message": "Invalidated 0 cached responses"}

	def fake_post(url, **kwargs):
		return _Reply()

	def fake_delete(url, **kwargs):
		purges.append((url, kwargs.get("headers")))
		return _Reply()

	real_post, real_delete, start_dir = requests.post, requests.delete, os.getcwd()
	requests.post, requests.delete = fake_post, fake_delete
	try:
		with tempfile.TemporaryDirectory() as folder:
			os.chdir(folder)
			try:
				uploaded = upload_to_answers_api([{"title": "Self test"}], "tyfy", key, ["https://answers.invalid"])
			finally:
				os.chdir(start_dir)
	finally:
		requests.post, requests.delete = real_post, real_delete
	return uploaded and purges == [("https://answers.invalid/cache/collections/tyfy", {"Authorization": key})]


def _self_test() -> int:
	"""Check clean_markdown's comment handling, and that the cache purge sends the API
	key, without touching the network. Exit 0 when every case passes, 1 when any fails."""
	archive_tag = (
		"{/* The slug says archive-tag but tags have no archive. It stays because this repo has "
		"no redirect mechanism; the page states it in the body instead (tallyfy/documentation#277). */}\n\n"
		"## Endpoint\n\n`DELETE /organizations/{org_id}/tags/{tag_id}`\n"
	)
	cases = [
		("archive-tag comment is dropped", archive_tag, ["Endpoint", "{org_id}", "{tag_id}"], ["slug says", "{/*", "*/}"]),
		("multi-line comment is dropped", "Before\n{/* line one\nline two */}\nAfter", ["Before", "After"], ["line one", "line two"]),
		("inline comment keeps both words", "alpha {/* hidden */} omega", ["alpha omega"], ["hidden"]),
		("two comments, text between kept", "a {/* x */} middle {/* y */} b", ["middle"], ["x */", "y */"]),
		("no comment, placeholders untouched", "Use {org_id} and {tag_id} here.", ["{org_id}", "{tag_id}"], []),
		("HTML comment still dropped", "keep <!-- gone --> this", ["keep this"], ["gone"]),
	]
	failed = 0
	for name, src, must, must_not in cases:
		out = clean_markdown(src)
		bad = [m for m in must if m not in out] + [m for m in must_not if m in out]
		print(("PASS " if not bad else "FAIL ") + name + ("" if not bad else f": {bad!r} in {out!r}"))
		failed += bool(bad)
	sends_key = _purge_sends_the_key()
	print(("PASS " if sends_key else "FAIL ") + "cache purge sends the API key")
	failed += not sends_key
	total = len(cases) + 1
	print(f"{total - failed}/{total} passed")
	return 1 if failed else 0


if __name__ == "__main__":
	if "--self-test" in sys.argv[1:]:
		sys.exit(_self_test())
	main()
