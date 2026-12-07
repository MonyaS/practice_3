from __future__ import annotations


def get_list_with_pagination(
    objects: list, limit: int, offset: int, total_count: int
) -> dict:
    """Get paginated list with limit, offset and total.

    Args:
        objects: List of objects to return
        limit: Maximum number of items to return
        offset: Number of records to skip
        total_count: Total number of all items available in database

    Returns:
        Dict with object, data, limit, offset, total
    """

    return {
        "object": "list",
        "data": objects,
        "limit": limit,
        "offset": offset,
        "total": total_count,
    }
