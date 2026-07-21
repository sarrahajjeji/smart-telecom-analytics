<?php

namespace App\Controller;

use Doctrine\DBAL\Connection;
use Doctrine\DBAL\ParameterType;
use Symfony\Bundle\FrameworkBundle\Controller\AbstractController;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;

final class ClientListController extends AbstractController
{
    #[Route('/admin/clients', name: 'app_admin_clients')]
    public function index(Request $request, Connection $connection): Response
    {
        $recherche = trim((string) $request->query->get('q', ''));
        $gouvernorat = (string) $request->query->get('gouvernorat', '');
        $page = max(1, (int) $request->query->get('page', 1));
        $parPage = 20;
        $offset = ($page - 1) * $parPage;

        // Construction dynamique des conditions
        $conditions = [];
        $params = [];

        if ($recherche !== '') {
            $conditions[] = '(c.nom LIKE :recherche OR c.prenom LIKE :recherche OR u.email LIKE :recherche)';
            $params['recherche'] = '%' . $recherche . '%';
        }

        if ($gouvernorat !== '') {
            $conditions[] = 'c.gouvernorat = :gouvernorat';
            $params['gouvernorat'] = $gouvernorat;
        }

        $whereSql = count($conditions) > 0 ? 'WHERE ' . implode(' AND ', $conditions) : '';

        // Nombre total de résultats (pour la pagination)
        $totalResultats = (int) $connection->fetchOne(
            "SELECT COUNT(*) FROM client c
             INNER JOIN user u ON u.id = c.user_id
             $whereSql",
            $params
        );

        // Récupération de la page demandée
        $sql = "SELECT c.id, c.nom, c.prenom, c.telephone, c.gouvernorat, c.type_abonnement, c.date_inscription, u.email
                FROM client c
                INNER JOIN user u ON u.id = c.user_id
                $whereSql
                ORDER BY c.id DESC
                LIMIT :limit OFFSET :offset";

        $stmt = $connection->prepare($sql);
        foreach ($params as $key => $value) {
            $stmt->bindValue($key, $value);
        }
        $stmt->bindValue('limit', $parPage, ParameterType::INTEGER);
        $stmt->bindValue('offset', $offset, ParameterType::INTEGER);
        $clients = $stmt->executeQuery()->fetchAllAssociative();

        $nbPages = (int) ceil($totalResultats / $parPage);

        // Liste des gouvernorats pour le filtre déroulant
        $gouvernorats = $connection->fetchFirstColumn(
            'SELECT DISTINCT gouvernorat FROM client ORDER BY gouvernorat ASC'
        );

        return $this->render('admin_dashboard/clients.html.twig', [
            'clients' => $clients,
            'totalResultats' => $totalResultats,
            'page' => $page,
            'nbPages' => $nbPages,
            'recherche' => $recherche,
            'gouvernoratSelectionne' => $gouvernorat,
            'gouvernorats' => $gouvernorats,
        ]);
    }
}