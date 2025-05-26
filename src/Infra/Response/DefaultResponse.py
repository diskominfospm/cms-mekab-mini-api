from fastapi.responses import JSONResponse

class DefaultResponse:
    def response_success(data=None, message="Success", code=200, status_code=200):
        return JSONResponse(
            content={
                "data": data,
                "message": message,
                "code": code
            },
            status_code=status_code
        )

    def response_error(message="Terjadi kesalahan", code=500, status_code=500, data=None):
        return JSONResponse(
            content={
                "data": data,
                "message": message,
                "code": code
            },
            status_code=status_code
        )
