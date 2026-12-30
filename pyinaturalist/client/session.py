"""Session class and related functions for preparing and sending API requests"""

import json
import threading
from collections import defaultdict
from collections.abc import Mapping
from datetime import timedelta
from importlib.metadata import version as pkg_version
from json import JSONDecodeError
from logging import DEBUG, INFO, getLogger
from os import getenv
from typing import TYPE_CHECKING, Any

from requests import ConnectionError, PreparedRequest, Request, Response, Session
from requests.adapters import HTTPAdapter
from requests.utils import default_user_agent
from requests_cache import (
    AnyRequest,
    CachedResponse,
    CacheMixin,
    ExpirationPatterns,
    ExpirationTime,
)
from requests_ratelimiter import (
    AbstractBucket,
    Duration,
    HostBucketFactory,
    InMemoryBucket,
    Limiter,
    LimiterMixin,
    Rate,
    SQLiteBucket,
)
from urllib3.util import Retry, Timeout
from urllib3.util.timeout import _DEFAULT_TIMEOUT as _UNSET
from urllib3.util.timeout import _TYPE_TIMEOUT as TimeoutType

from pyinaturalist.constants import (
    API_V0,
    CACHE_EXPIRATION,
    CACHE_FILE,
    CONNECT_TIMEOUT,
    IGNORED_PARAMETERS,
    RATELIMIT_FILE,
    REQUEST_BURST_RATE,
    REQUEST_RETRIES,
    REQUEST_TIMEOUT,
    REQUESTS_PER_DAY,
    REQUESTS_PER_MINUTE,
    REQUESTS_PER_SECOND,
    RETRY_BACKOFF,
    RETRY_STATUSES,
    RETRYABLE_CONNECTION_ERRORS,
    WRITE_HTTP_METHODS,
    WRITE_TIMEOUT,
    FileOrPath,
    MultiInt,
    PathOrStr,
    RequestParams,
)
from pyinaturalist.converters import ensure_file_obj, format_file_size
from pyinaturalist.request_params import (
    convert_url_ids,
    preprocess_request_body,
    preprocess_request_params,
)

_logger = getLogger('pyinaturalist')
thread_local = threading.local()


class ClientSession(CacheMixin, LimiterMixin, Session):
    """Custom session class used for sending API requests. Combines the following features and
    settings:

    * Caching
    * Rate-limiting (skipped for cached requests)
    * Retries
    * Timeouts
    """

    def __init__(
        self,
        cache_file: FileOrPath = CACHE_FILE,
        cache_control: bool = True,
        expire_after: ExpirationTime | None = None,
        urls_expire_after: ExpirationPatterns | None = None,
        per_second: float = REQUESTS_PER_SECOND,
        per_minute: float = REQUESTS_PER_MINUTE,
        per_day: float = REQUESTS_PER_DAY,
        burst: int = REQUEST_BURST_RATE,
        bucket_class: type[AbstractBucket] = SQLiteBucket,
        backoff_factor: float = RETRY_BACKOFF,
        ratelimit_path: PathOrStr | None = RATELIMIT_FILE,
        use_file_lock: bool = False,
        max_retries: int = REQUEST_RETRIES,
        timeout: float | None = REQUEST_TIMEOUT,
        write_timeout: float | None = WRITE_TIMEOUT,
        user_agent: str | None = None,
        **kwargs,
    ):
        """Get a Session object, optionally with custom settings for caching and rate-limiting.

        Args:
            cache_file: Cache file path to use; defaults to the system default cache directory
            cache_control: Use server-provided Cache-Control headers to set cache expiration when
                possible (instead of ``expire_after`` or ``urls_expire_after``)
            expire_after: How long to keep cached API requests; for advanced options, see
                `requests-cache: Expiration <https://requests-cache.readthedocs.io/en/stable/user_guide/expiration.html>`_
            urls_expire_after Glob patterns for per-URL cache expiration; See
                `requests-cache: URL Patterns <https://requests-cache.readthedocs.io/en/stable/user_guide/expiration.html#url-patterns>`_
            per_second: Max requests per second
            per_minute: Max requests per minute
            per_day: Max requests per day
            burst: Max number of consecutive requests allowed before applying per-second rate-limiting
            bucket_class: Rate-limiting backend to use; defaults to a persistent SQLite database.
            backoff_factor: Factor for increasing delays between retries
            ratelimit_path: Path to SQLite database for rate-limiting;
                defaults to the system default cache directory
            use_file_lock: Use a file lock for the rate limit database; needed for multiprocess
                usage.
            max_retries: Maximum number of times to retry a failed request
            timeout: Maximum number of seconds to wait for a response from the server;
                 Set to ``None`` to disable all timeouts
            write_timeout: Maximum number of seconds to wait for sending data (create/update);
                ignored if ``timeout=None``
            user_agent: Additional User-Agent info to pass to API requests
            kwargs: Additional keyword arguments for :py:class:`~requests_cache.session.CachedSession`
                and/or :py:class:`~requests_ratelimiter.requests_ratelimiter.LimiterSession`
        """
        # Extend default URL expiration patterns with user-provided ones, if any
        url_patterns = CACHE_EXPIRATION
        if urls_expire_after:
            url_patterns.update(urls_expire_after)
        self.read_timeout = timeout
        self.write_timeout = write_timeout

        # Extra args to pass to rate limiter backend
        bucket_kwargs = kwargs.pop('bucket_kwargs', {})
        bucket_kwargs.setdefault('create_new_table', True)
        if ratelimit_path:
            bucket_kwargs['db_path'] = str(ratelimit_path)
        if bucket_class is FileLockSQLiteBucket or use_file_lock:
            bucket_class = SQLiteBucket
            bucket_kwargs['use_file_lock'] = True

        super().__init__(  # type: ignore  # false positive
            # Cache settings
            cache_name=cache_file,
            backend='sqlite',
            cache_control=cache_control,
            expire_after=expire_after,
            urls_expire_after=url_patterns,
            ignored_parameters=IGNORED_PARAMETERS,
            stale_if_error=True,
            # Rate limit settings
            bucket_class=bucket_class,
            bucket_kwargs=bucket_kwargs,
            per_second=per_second,
            per_minute=per_minute,
            per_day=per_day,
            per_host=True,
            burst=burst,
            **kwargs,
        )

        # Separate rate limiter for forced refresh requests.
        refresh_factory = HostBucketFactory(
            bucket_class=InMemoryBucket,
            rates=[Rate(1, Duration.SECOND * 122)],
        )
        self.refresh_limiter = Limiter(refresh_factory)

        # Retry settings
        self.retries = Retry(
            total=max_retries,
            backoff_factor=backoff_factor,
            status_forcelist=RETRY_STATUSES,
        )
        adapter = HTTPAdapter(max_retries=self.retries)
        self.mount('https://', adapter)

        # Default headers
        self.headers['Accept'] = 'application/json'
        user_agent_details = [
            default_user_agent(),
            f'pyinaturalist/{pkg_version("pyinaturalist")}',
            user_agent or '',
        ]
        self.headers['User-Agent'] = ' '.join(user_agent_details).strip()

    def prepare_inat_request(
        self,
        method: str,
        url: str,
        access_token: str | None = None,
        data: dict | None = None,
        files: FileOrPath | None = None,
        headers: dict | None = None,
        ids: MultiInt | None = None,
        json: dict | None = None,
        params: RequestParams | None = None,
        allow_str_ids: bool = False,
        **kwargs,
    ) -> Request:
        """Translate pyinaturalist-specific options into standard request arguments"""
        # Prepare request params and URL
        params = preprocess_request_params(params, uppercase_licenses=url.startswith(API_V0))
        url = convert_url_ids(url, ids, allow_str_ids)

        # Set auth header
        headers = headers or {}
        if access_token:
            headers['Authorization'] = f'Bearer {access_token}'

        # Convert any datetimes in request body, and read any files or URLs for uploading
        json = preprocess_request_body(json)
        if files:
            files = {'file': ensure_file_obj(files, self)}  # type: ignore

        # Convert into a PreparedRequest
        return Request(
            method=method,
            url=url,
            data=data,
            files=files,
            headers=headers,
            json=json,
            params=params,
            **kwargs,
        )

    def request(  # type: ignore
        self,
        method: str,
        url: str,
        headers: dict | None = None,
        json: dict | None = None,
        access_token: str | None = None,
        allow_redirects: bool = False,
        allow_str_ids: bool = False,
        data: dict | None = None,
        dry_run: bool = False,
        expire_after: ExpirationTime | None = None,
        files: FileOrPath | None = None,
        ids: MultiInt | None = None,
        only_if_cached: bool = False,
        raise_for_status: bool = True,
        refresh: bool = False,
        force_refresh: bool = False,
        stream: bool = False,
        timeout: TimeoutType | Timeout = _UNSET,
        verify: bool = True,
        **params: RequestParams,
    ) -> Response:
        """Wrapper around :py:func:`requests.request` with additional options specific to iNat API requests

        Args:
            method: HTTP method
            url: Request URL
            headers: Request headers
            json: JSON request body
            access_token: access_token: the access token, as returned by :func:`get_access_token()`
            dry_run: Just log the request instead of sending a real request
            data: Form data to include in the request body (for multipart uploads)
            expire_after: How long to keep cached API requests
            files: File object, path, or URL to upload
            ids: One or more integer IDs used as REST resource(s) to request
            only_if_cached: Only return a response if it is cached
            raise_for_status: Raise an exception if the response status is not 2xx
            refresh: Revalidate with the server before using a cached response, and refresh if needed
                (e.g., a "soft refresh," like F5 in a browser)
            force_refresh: Always make a new request, and overwrite any previously cached response
                (e.g., a "hard refresh", like Ctrl-F5 in a browser))
            stream: Stream the response content
            timeout: Time (in seconds) to wait for a response from the server; if exceeded, a
                :py:exc:`requests.exceptions.Timeout` will be raised.
            verify: Verify SSL certificates
            params: All other keyword arguments will be interpreted as request parameters

        Returns:
            API response
        """
        request = self.prepare_inat_request(
            method=method,
            url=url,
            access_token=access_token,
            allow_str_ids=allow_str_ids,
            data=data,
            files=files,
            headers=headers,
            ids=ids,
            json=json,
            params=params,
        )

        response = self.send(
            request,
            dry_run=dry_run,
            expire_after=expire_after,
            only_if_cached=only_if_cached,
            refresh=refresh,
            force_refresh=force_refresh,
            timeout=timeout,
            allow_redirects=allow_redirects,
            stream=stream,
            verify=verify,
        )

        # Raise an exception if the request failed (after retries are exceeded)
        if raise_for_status:
            response.raise_for_status()
        return response

    def send(  # type: ignore[override]
        self,
        request: AnyRequest,
        dry_run: bool = False,
        expire_after: ExpirationTime | None = None,
        refresh: bool = False,
        force_refresh: bool = False,
        retries: Retry | None = None,
        timeout: TimeoutType | Timeout = _UNSET,
        **kwargs,
    ) -> Response:
        """Send a request with caching, rate-limiting, and retries

        Args:
            request: Prepared request to send
            dry_run: Just log the request instead of sending a real request
            expire_after: How long to keep cached API requests
            refresh: Revalidate with the server before using a cached response, and refresh if needed
            force_refresh: Always make a new request, and overwrite any previously cached response
            timeout: Maximum number of seconds to wait for a response from the server

        **Note:** :py:meth:`requests.Session.send` accepts separate timeout values for connect and
        read timeouts. The ``timeout`` argument will be used as the read timeout.
        """
        if not isinstance(request, PreparedRequest):
            request = super().prepare_request(request)
        if timeout is _UNSET:
            timeout = RequestTimeout(request.method, self.read_timeout, self.write_timeout)

        if _logger.level <= INFO:
            _logger.info(format_request(request, dry_run, timeout=timeout))

        # Make a mock request, if specified
        if dry_run or is_dry_run_enabled(request.method):
            return MockResponse(request)

        # Send the request and validate the response
        try:
            response = super().send(
                request,
                expire_after=expire_after,
                refresh=refresh,
                force_refresh=force_refresh,
                timeout=timeout,  # type: ignore[arg-type]
                **kwargs,
            )
        # Handle connection errors not captured by urllib3 retry handling (write timeouts, remote disconnects);
        except ConnectionError as e:
            if not any(msg in str(e).lower() for msg in RETRYABLE_CONNECTION_ERRORS):
                raise
            _logger.debug('Connection error:', exc_info=True)
            _logger.warning('Connection error; retrying...')

            # Reuse the same retry object to share retry state and limits
            retries = retries or self.retries
            retries = retries.increment(request.method, request.url, error=e)
            # Wait with configured backoff before retrying
            retries.sleep()
            return self.send(request, retries=retries, timeout=timeout, **kwargs)

        response = self._validate_json(
            request,
            response,
            expire_after=expire_after,
            retries=retries,
            timeout=timeout,
            **kwargs,
        )

        if _logger.level <= DEBUG:
            _logger.debug(format_response(response))
        return response

    def get_refresh_params(self, endpoint) -> dict:
        """In some cases, we need to be sure we have the most recent version of a resource, for example
        when updating projects. Normally we would handle this with cache headers, but the CDN cache does
        not respect these if the cached response is less than ~2 minutes old.

        The iNat webapp handles this by adding an extra `v` request parameter, which results in a
        different cache key. This function does the same by tracking a separate rate limit per value,
        and finding the lowest value that is certain to result in a fresh response.
        """
        v = 0
        while True:
            name = f'{endpoint}?v={v}'
            if self.refresh_limiter.try_acquire(name, blocking=False):
                break
            _logger.debug(f'{name} cannot be refreshed yet')
            v += 1

        return {'refresh': True, 'v': v} if v > 0 else {'refresh': True}

    def _validate_json(
        self,
        request: PreparedRequest,
        response: Response,
        retries: Retry | None = None,
        **kwargs,
    ) -> Response:
        """Occasionally, the API may return invalid (truncated) JSON, requiring a retry. This method
        checks for this condition, treats it as a request error, and applies existing retry settings
        (so behavior is consistent with ``urllib3.ConnectionPool.urlopen()``).
        """
        # Skip for non-JSON responses
        if not response.headers.get('Content-Type', '').startswith('application/json'):
            return response

        # Attempt to decode the response content as JSON
        try:
            response_json = response.json()
        # Update retry state and wait before sending the request again
        except JSONDecodeError as e:
            _logger.info('Invalid JSON response; retrying...')
            retries = retries or self.retries
            retries = retries.increment(
                response.request.method,
                response.request.url,
                error=e,
            )
            retries.sleep()
            kwargs['force_refresh'] = True
            kwargs['retries'] = retries
            return self.send(request, **kwargs)
        # Save decoded JSON on response object, to avoid decoding twice
        else:
            response.json = lambda **kwargs: response_json  # type: ignore
            return response

    def close(self):
        """Close cache and rate limit backends to avoid unclosed SQLite connections."""
        self.cache.close()
        for bucket in self.limiter.bucket_factory.get_buckets() or []:
            bucket.close()
        self.limiter.close()

        super().close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


class RequestTimeout(Timeout):
    """Timeout class that adjusts timeouts for write operations"""

    def __init__(
        self,
        method: str,
        read_timeout: TimeoutType,
        write_timeout: TimeoutType,
    ):
        # A None read_timeout or explicit None request_timeout disables timeouts entirely
        if read_timeout is None:
            super().__init__(connect=None, read=None)
            return

        # During the body-send phase, urllib3 applies the connect timeout to socket write operations;
        # so effectively, "connect timeout" is actually "connect+send" for file uploads.
        is_write = method in ('POST', 'PUT')
        request_timeout = write_timeout if is_write else read_timeout
        connect_timeout = request_timeout if is_write else CONNECT_TIMEOUT
        super().__init__(connect=connect_timeout, read=request_timeout)


class FileLockSQLiteBucket(SQLiteBucket):
    """Bucket backed by a SQLite database and file lock.

    .. deprecated::
        Use ``ClientSession(use_file_lock=True)`` instead.
        This class is kept for backwards-compatibility.
    """

    pass


def delete(url: str, session: ClientSession | None = None, **kwargs) -> Response:
    """Wrapper around :py:func:`requests.delete` with additional options specific to iNat API requests"""
    session = session or get_local_session()
    return session.request('DELETE', url, **kwargs)


def get(url: str, session: ClientSession | None = None, **kwargs) -> Response:
    """Wrapper around :py:func:`requests.get` with additional options specific to iNat API requests"""
    session = session or get_local_session()
    return session.request('GET', url, **kwargs)


def post(url: str, session: ClientSession | None = None, **kwargs) -> Response:
    """Wrapper around :py:func:`requests.post` with additional options specific to iNat API requests"""
    session = session or get_local_session()
    return session.request('POST', url, **kwargs)


def put(url: str, session: ClientSession | None = None, **kwargs) -> Response:
    """Wrapper around :py:func:`requests.put` with additional options specific to iNat API requests"""
    session = session or get_local_session()
    return session.request('PUT', url, **kwargs)


def clear_cache():
    """Clear all cached API responses"""
    get_local_session().cache.clear()


def get_local_session(**kwargs) -> ClientSession:
    """Get a thread-local Session object with default settings. This will be reused across requests
    to take advantage of connection pooling and (optionally) caching. If used in a multi-threaded
    context (for example, a :py:class:`~concurrent.futures.ThreadPoolExecutor`), this will create
    and store a separate session object for each thread.

    Args:
        kwargs: Keyword arguments for :py:func:`.ClientSession`
    """
    if not hasattr(thread_local, 'session'):
        thread_local.session = ClientSession(**kwargs)
    return thread_local.session


class MockResponse(CachedResponse):
    """A mock response to return in dry-run mode.
    This behaves the same as a cached response, but with the following additions:

    * Adds default response values
    * Returns a ``defaultdict`` when calling ``json()``, to accommodate checking for arbitrary keys
    """

    def __init__(self, request: PreparedRequest | None = None, **kwargs):
        json_content = {
            'results': [],
            'total_results': 0,
            'access_token': '',
            'id': 'placeholder-id',
        }
        default_kwargs = {
            'headers': {'Cache-Control': 'no-store'},
            'request': request or PreparedRequest(),
            'status_code': 200,
            'reason': 'DRY_RUN',
            'content': json.dumps(json_content).encode(),
        }
        default_kwargs.update(kwargs)
        super().__init__(**default_kwargs)

    def json(self, **kwargs):
        return defaultdict(str, super().json(**kwargs))


def is_dry_run_enabled(method: str) -> bool:
    """A wrapper to determine if dry-run (aka test mode) has been enabled via either
    a constant or an environment variable. Dry-run mode may be enabled for either write
    requests, or all requests.
    """
    dry_run_enabled = _env_to_bool('DRY_RUN_ENABLED')
    dry_run_write_only = _env_to_bool('DRY_RUN_WRITE_ONLY') and method in WRITE_HTTP_METHODS
    return dry_run_enabled or dry_run_write_only


def _env_to_bool(environment_variable: str) -> bool:
    """Translate an environment variable to a boolean value, accounting for minor
    variations (case, None vs. False, etc.)
    """
    env_value = getenv(environment_variable)
    return bool(env_value) and str(env_value).lower() not in ['false', 'none']


def format_request(request: PreparedRequest, dry_run: bool = False, timeout: Any = None) -> str:
    """Format HTTP request info"""
    headers = _format_headers(request.headers)
    body = _format_body(request.body)
    dry_run_str = ' (DRY RUN) ' if dry_run else ''
    timeout_str = f'timeout={timeout}\n' if timeout else ''
    return (
        f'Request:{dry_run_str}\n{request.method} {request.url}\n{headers}\n{timeout_str}\n{body}'
    )


def format_response(response: Response) -> str:
    """Format HTTP response info, including whether it came from the cache"""
    error_msg = f' {response.text}' if not response.ok else ''

    return (
        f'Response ({_format_expiration(response)}):\n'
        f'{response.status_code} {response.reason}{error_msg}\n'
        f'{_format_transfer(response)}\n'
        f'{_format_headers(response.headers)}'
    )


def _format_expiration(response: Response) -> str:
    if not getattr(response, 'from_cache', False):
        return 'not cached'
    if TYPE_CHECKING:
        assert isinstance(response, CachedResponse)
    if response.expires:
        expires_delta = timedelta(seconds=response.expires_delta)
        expires_str = f'expires in {expires_delta}'
    else:
        expires_str = 'never expires'
    return f'cached; {expires_str}'


def _format_transfer(response: Response) -> str:
    elapsed = response.elapsed.total_seconds()
    transfer_str = f'Elapsed: {elapsed:.3f}s'

    try:
        sent_size = int(response.request.headers.get('Content-Length', 0))
    except (AttributeError, TypeError, ValueError):
        sent_size = 0

    if sent_size and elapsed > 0:
        rate = format_file_size(int(sent_size / elapsed))
        transfer_str += f'; sent {format_file_size(sent_size)} @ {rate}/s'

    return transfer_str


def _format_headers(headers: Mapping) -> str:
    ignore_headers = [
        'Access-Control-Allow-Headers',
        'Access-Control-Allow-Methods',
        'Access-Control-Allow-Origin',
        'X-Content-Type-Options',
    ]
    headers_dict = {k: v for k, v in headers.items() if k not in ignore_headers}
    if 'Authorization' in headers_dict:
        headers_dict['Authorization'] = '[REDACTED]'

    return '\n'.join([f'{k}: {v}' for k, v in headers_dict.items()])


def _format_body(body) -> str:
    if not body:
        return ''
    try:
        body = json.loads(body)
        for key in ['password', 'client_secret']:
            if key in body:
                body[key] = '[REDACTED]'
        return body
    except Exception:
        size_str = f' ({format_file_size(len(body))})' if isinstance(body, (str, bytes)) else ''
        return f'(non-JSON request body{size_str})'
