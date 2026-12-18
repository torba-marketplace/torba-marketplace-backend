import pytest
from django.http import Http404
from django.urls import path
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotAuthenticated
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.common.exceptions import ApiError


class _Serializer(serializers.Serializer):
    email = serializers.EmailField()
    age = serializers.IntegerField()

    def validate(self, attrs):
        if attrs['age'] < 18:
            raise serializers.ValidationError('Too young.')
        return attrs


@api_view(['POST'])
@permission_classes([AllowAny])
def _validate(request):
    serializer = _Serializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    return Response({'ok': True})


@api_view(['GET'])
@permission_classes([AllowAny])
def _conflict(request):
    raise ApiError('account_exists', 'Account already exists.', status=409, actions=['login'])


@api_view(['GET'])
@permission_classes([AllowAny])
def _unauthenticated(request):
    raise NotAuthenticated()


@api_view(['GET'])
@permission_classes([AllowAny])
def _missing(request):
    raise Http404


urlpatterns = [
    path('validate', _validate),
    path('conflict', _conflict),
    path('unauthenticated', _unauthenticated),
    path('missing', _missing),
]

pytestmark = pytest.mark.urls(__name__)


def test_field_errors(client):
    response = client.post('/validate', {'email': 'nope'}, content_type='application/json')
    assert response.status_code == 400
    assert response.json() == {
        'error': {
            'code': 'validation_error',
            'message': 'Invalid input.',
            'fields': {
                'email': ['Enter a valid email address.'],
                'age': ['This field is required.'],
            },
        }
    }


def test_non_field_error_becomes_message(client):
    response = client.post(
        '/validate', {'email': 'a@example.com', 'age': 5}, content_type='application/json'
    )
    assert response.status_code == 400
    assert response.json() == {'error': {'code': 'validation_error', 'message': 'Too young.'}}


def test_api_error_with_extra_payload(client):
    response = client.get('/conflict')
    assert response.status_code == 409
    assert response.json() == {
        'error': {
            'code': 'account_exists',
            'message': 'Account already exists.',
            'actions': ['login'],
        }
    }


def test_drf_exception_keeps_its_code(client):
    response = client.get('/unauthenticated')
    assert response.status_code in (401, 403)
    assert response.json()['error']['code'] == 'not_authenticated'


def test_django_404(client):
    response = client.get('/missing')
    assert response.status_code == 404
    assert response.json()['error']['code'] == 'not_found'
