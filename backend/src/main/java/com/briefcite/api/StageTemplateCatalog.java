package com.briefcite.api;

import java.util.List;
import org.springframework.stereotype.Component;

@Component
public class StageTemplateCatalog {
    public record StageTemplate(String type, String label, String route, String routeLabel,
            String step, String stepLabel, String defaultAuthority) {}

    private static final List<StageTemplate> TEMPLATES = List.of(
            template("BANK_CUSTOMER_SERVICE", "Reclamación al servicio de atención al cliente",
                    "EXTRAJUDICIAL", "Vía extrajudicial", "BANK_CLAIM", "Reclamación bancaria",
                    "Servicio de atención al cliente de la entidad"),
            template("BANK_OF_SPAIN", "Reclamación ante el Banco de España",
                    "ADMINISTRATIVE", "Vía administrativa", "SUPERVISORY_CLAIM",
                    "Reclamación supervisora", "Banco de España"),
            template("BROKER_PLATFORM_CLAIM", "Reclamación a broker o plataforma",
                    "EXTRAJUDICIAL", "Vía extrajudicial", "PLATFORM_CLAIM",
                    "Reclamación a la plataforma", "Broker o plataforma de trading"),
            template("NEGOTIATION", "Negociación previa",
                    "EXTRAJUDICIAL", "Vía extrajudicial", "NEGOTIATION",
                    "Negociación", "Contraparte"),
            template("CONTENT_PLATFORM", "Retirada de contenido en plataforma",
                    "PLATFORM", "Procedimiento de plataforma", "NOTICE_AND_ACTION",
                    "Notificación y acción", "Plataforma digital"),
            template("AEPD", "Procedimiento ante la AEPD",
                    "ADMINISTRATIVE", "Vía administrativa", "DATA_PROTECTION_PROCEEDING",
                    "Protección de datos", "Agencia Española de Protección de Datos"),
            template("CRIMINAL_PROCEEDINGS", "Vía penal",
                    "CRIMINAL", "Vía penal", "CRIMINAL_PROCEEDING",
                    "Procedimiento penal", "Juzgado o fiscalía competente"),
            template("FIRST_INSTANCE", "Primera instancia",
                    "CIVIL", "Vía civil", "FIRST_INSTANCE",
                    "Primera instancia", "Juzgado de primera instancia"),
            template("APPEAL", "Apelación",
                    "CIVIL", "Vía civil", "APPEAL",
                    "Recurso de apelación", "Audiencia Provincial"),
            template("CASSATION", "Casación",
                    "CIVIL", "Vía civil", "CASSATION",
                    "Recurso de casación", "Tribunal Supremo"),
            template("ENFORCEMENT", "Ejecución",
                    "ENFORCEMENT", "Vía de ejecución", "ENFORCEMENT",
                    "Ejecución", "Órgano judicial de ejecución")
    );

    public List<StageTemplate> all() {
        return TEMPLATES;
    }

    public StageTemplate require(String type) {
        return TEMPLATES.stream().filter(template -> template.type().equals(type)).findFirst()
                .orElseThrow(() -> new DocumentApiException(
                        org.springframework.http.HttpStatus.BAD_REQUEST, "invalid_stage_type",
                        "El tipo de etapa no está disponible"));
    }

    private static StageTemplate template(String type, String label, String route,
            String routeLabel, String step, String stepLabel, String authority) {
        return new StageTemplate(type, label, route, routeLabel, step, stepLabel, authority);
    }
}
