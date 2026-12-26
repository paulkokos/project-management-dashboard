"""
Elasticsearch search functionality for projects
"""

from django.db.models import Count, Q
from haystack.query import SearchQuerySet
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Project
from .serializers import ProjectListSerializer


def accessible_projects_for(user):
    """Non-deleted projects the user may see: all for a superuser, otherwise
    the ones they own or are a team member of. Runs in the database, so the
    access check does not depend on the search engine."""
    projects = Project.objects.filter(deleted_at__isnull=True)
    if user.is_superuser:
        return projects
    return projects.filter(
        Q(owner=user) | Q(team_members_details__user=user)
    ).distinct()


def text_match_ids(sqs):
    """Project ids from a search queryset, in relevance order."""
    return [int(result.pk) for result in sqs]


class ProjectSearchViewSet(viewsets.ViewSet):
    """
    ViewSet for searching projects using Elasticsearch

    Provides full-text search across project titles, descriptions, and tags
    with faceting and filtering capabilities.
    """

    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=["get"])
    def search(self, request):
        """
        Full-text search across projects

        Query Parameters:
        - q: Search query (required)
        - status: Filter by status (optional)
        - health: Filter by health (optional)
        - owner: Filter by owner username (optional)
        - page: Page number (default: 1)
        - page_size: Results per page (default: 20)

        Returns:
        - results: List of matching projects
        - facets: Available filter options with counts
        - total: Total number of results
        - page: Current page number
        """
        query = request.query_params.get("q", "")
        status_filter = request.query_params.get("status")
        health_filter = request.query_params.get("health")
        owner_filter = request.query_params.get("owner")
        page = int(request.query_params.get("page", 1))
        page_size = int(request.query_params.get("page_size", 20))

        if not query:
            return Response(
                {"error": "Search query (q) is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Text matching is the search engine's job; everything else
        # (access, filters, counts, facets, pagination) runs in the database.
        matched_ids = text_match_ids(
            SearchQuerySet().models(Project).filter(content=query)
        )

        projects = accessible_projects_for(request.user).filter(id__in=matched_ids)
        if status_filter:
            projects = projects.filter(status=status_filter)
        if health_filter:
            projects = projects.filter(health=health_filter)
        if owner_filter:
            projects = projects.filter(owner__username=owner_filter)

        total = projects.count()

        def facet(field):
            rows = (
                projects.order_by().values(field).annotate(n=Count("id", distinct=True))
            )
            return {row[field]: row["n"] for row in rows}

        facets = {
            "statuses": facet("status"),
            "healths": facet("health"),
            "owners": facet("owner__username"),
        }

        # Keep the search engine's relevance order, then paginate
        rank = {project_id: i for i, project_id in enumerate(matched_ids)}
        allowed_ids = sorted(projects.values_list("id", flat=True), key=rank.get)
        start = (page - 1) * page_size
        page_ids = allowed_ids[start : start + page_size]
        projects = sorted(
            Project.objects.filter(id__in=page_ids)
            .select_related("owner")
            .prefetch_related("tags", "team_members"),
            key=lambda project: rank[project.id],
        )

        # Serialize results
        serializer = ProjectListSerializer(projects, many=True)

        return Response(
            {
                "results": serializer.data,
                "facets": facets,
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": (total + page_size - 1) // page_size,
            }
        )

    @action(detail=False, methods=["get"])
    def autocomplete(self, request):
        """
        Search suggestions for autocomplete

        Query Parameters:
        - q: Partial query for suggestions (required)
        - limit: Number of suggestions (default: 10)

        Returns:
        - suggestions: List of suggested titles and tags
        """
        query = request.query_params.get("q", "").strip()
        limit = int(request.query_params.get("limit", 10))

        if not query or len(query) < 2:
            return Response({"suggestions": []})

        matched_ids = text_match_ids(
            SearchQuerySet().models(Project).filter(content__istartswith=query)
        )
        rank = {project_id: i for i, project_id in enumerate(matched_ids)}
        projects = sorted(
            accessible_projects_for(request.user).filter(id__in=matched_ids),
            key=lambda project: rank[project.id],
        )[:limit]

        suggestions = [
            {"title": project.title, "id": project.id, "type": "project"}
            for project in projects
        ]

        return Response({"suggestions": suggestions[:limit]})
