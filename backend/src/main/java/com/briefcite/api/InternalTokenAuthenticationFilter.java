package com.briefcite.api;

import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.Arrays;
import java.util.List;
import org.springframework.http.MediaType;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;

public class InternalTokenAuthenticationFilter extends OncePerRequestFilter {
    public static final String HEADER_NAME = "X-Ingestion-Token";
    private final byte[] expectedToken;
    private final ObjectMapper json;

    public InternalTokenAuthenticationFilter(String expectedToken, ObjectMapper json) {
        if (expectedToken.length() < 32 || expectedToken.startsWith("replace-with-")) {
            throw new IllegalArgumentException(
                    "INTERNAL_INGESTION_TOKEN must be a random secret of at least 32 characters");
        }
        this.expectedToken = expectedToken.getBytes(StandardCharsets.UTF_8);
        this.json = json;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        return !request.getRequestURI().startsWith("/api/internal/");
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
            FilterChain chain) throws ServletException, IOException {
        if (hasSessionCookie(request) || !validToken(request.getHeader(HEADER_NAME))) {
            response.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
            response.setContentType(MediaType.APPLICATION_JSON_VALUE);
            json.writeValue(response.getOutputStream(), new ApiExceptionHandler.ErrorResponse(
                    "internal_auth_required", "Se requiere el token de ingesta interna", Instant.now()));
            return;
        }
        var authentication = UsernamePasswordAuthenticationToken.authenticated(
                "internal-ingestion", null, List.of(new SimpleGrantedAuthority("ROLE_INTERNAL")));
        SecurityContextHolder.getContext().setAuthentication(authentication);
        chain.doFilter(request, response);
    }

    private boolean hasSessionCookie(HttpServletRequest request) {
        Cookie[] cookies = request.getCookies();
        return cookies != null && Arrays.stream(cookies)
                .anyMatch(cookie -> SecurityConfig.COOKIE_NAME.equals(cookie.getName()));
    }

    private boolean validToken(String suppliedToken) {
        return suppliedToken != null && MessageDigest.isEqual(expectedToken,
                suppliedToken.getBytes(StandardCharsets.UTF_8));
    }
}
