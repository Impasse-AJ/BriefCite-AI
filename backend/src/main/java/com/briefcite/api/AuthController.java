package com.briefcite.api;

import jakarta.servlet.http.HttpServletRequest;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseCookie;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api/auth")
public class AuthController {
    private static final Duration TOKEN_LIFETIME = Duration.ofMinutes(30);
    private final JdbcTemplate jdbc;
    private final PasswordEncoder passwords;
    private final JwtEncoder encoder;
    private final String appMode;

    public AuthController(JdbcTemplate jdbc, PasswordEncoder passwords, JwtEncoder encoder,
            @Value("${app.mode}") String appMode) {
        if (!List.of("real", "demo").contains(appMode)) {
            throw new IllegalArgumentException("APP_MODE must be real or demo");
        }
        this.jdbc = jdbc;
        this.passwords = passwords;
        this.encoder = encoder;
        this.appMode = appMode;
    }

    public record LoginRequest(String email, String password) {
        @Override
        public String toString() {
            return "LoginRequest[redacted]";
        }
    }
    public record UserView(UUID id, String email, String name, String role, String appMode) {}
    private record UserRow(UUID id, String email, String passwordHash, String name,
            String role, boolean enabled) {
        UserView view(String appMode) {
            return new UserView(id, email, name, role, appMode);
        }
    }

    @PostMapping("/login")
    public ResponseEntity<UserView> login(@RequestBody LoginRequest request, HttpServletRequest servletRequest) {
        if (request.email() == null || request.password() == null) {
            throw unauthorized();
        }
        List<UserRow> users = jdbc.query(
                "SELECT id, email, password_hash, name, role, enabled FROM users WHERE lower(email) = ?",
                (rs, rowNum) -> new UserRow(rs.getObject("id", UUID.class), rs.getString("email"),
                        rs.getString("password_hash"), rs.getString("name"), rs.getString("role"),
                        rs.getBoolean("enabled")),
                request.email().trim().toLowerCase(Locale.ROOT));
        if (users.size() != 1 || !users.getFirst().enabled()
                || !passwords.matches(request.password(), users.getFirst().passwordHash())) {
            throw unauthorized();
        }
        UserRow user = users.getFirst();
        Instant now = Instant.now();
        JwtClaimsSet claims = JwtClaimsSet.builder()
                .issuer(SecurityConfig.ISSUER).subject(user.id().toString())
                .issuedAt(now).expiresAt(now.plus(TOKEN_LIFETIME))
                .id(UUID.randomUUID().toString()).claim("role", user.role()).build();
        String token = encoder.encode(JwtEncoderParameters.from(
                JwsHeader.with(MacAlgorithm.HS256).build(), claims)).getTokenValue();
        return ResponseEntity.ok()
                .header(HttpHeaders.SET_COOKIE, cookie(token, servletRequest, TOKEN_LIFETIME).toString())
                .body(user.view(appMode));
    }

    @PostMapping("/logout")
    public ResponseEntity<Void> logout(HttpServletRequest request) {
        return ResponseEntity.noContent()
                .header(HttpHeaders.SET_COOKIE, cookie("", request, Duration.ZERO).toString())
                .build();
    }

    @GetMapping("/me")
    public UserView me(@AuthenticationPrincipal Jwt jwt) {
        List<UserView> users = jdbc.query(
                "SELECT id, email, name, role FROM users WHERE id = ? AND enabled = true",
                (rs, rowNum) -> new UserView(rs.getObject("id", UUID.class), rs.getString("email"),
                        rs.getString("name"), rs.getString("role"), appMode),
                UUID.fromString(jwt.getSubject()));
        if (users.size() != 1) {
            throw unauthorized();
        }
        return users.getFirst();
    }

    private ResponseCookie cookie(String value, HttpServletRequest request, Duration lifetime) {
        String host = request.getServerName();
        boolean local = "localhost".equalsIgnoreCase(host) || "127.0.0.1".equals(host);
        return ResponseCookie.from(SecurityConfig.COOKIE_NAME, value)
                .httpOnly(true).secure(!local).sameSite("Strict")
                .path("/api").maxAge(lifetime).build();
    }

    private ResponseStatusException unauthorized() {
        return new ResponseStatusException(HttpStatus.UNAUTHORIZED, "Invalid credentials");
    }
}
